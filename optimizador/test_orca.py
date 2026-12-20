import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import orca


UUID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
SESION = "orca_session_id:" + UUID
CHAT = {"kind": "chat", "orcaSessionId": UUID}
RESPUESTA = {"kind": "message", "role": "assistant", "text": "Hecho"}


class Orca(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"ORCA_CLI_COMMAND": "orca de prueba"}))
        self.run = self.enterContext(patch("orca.subprocess.run"))

    def resultado(self, **datos):
        self.run.return_value = subprocess.CompletedProcess(
            [], 0, json.dumps({"ok": True, "result": datos}).encode()
        )

    def test_crear(self):
        self.resultado(outcome={"kind": "structured", "sessionId": UUID},
                       prompt={"outcome": "journaled"})
        raiz = Path.cwd().resolve()
        self.assertEqual(orca.crear(raiz, "análisis"), SESION)
        self.run.assert_called_once_with(
            ["orca de prueba", "agent", "launch", "--worktree", f"path:{raiz}",
             "--agent", "codex", "--surface", "chat", "--model", "gpt-6.3-astra",
             "--effort", "medium", "--prompt", "análisis", "--environment", "local", "--json"],
            cwd=raiz, capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
        )

    def test_rechaza_terminal_o_mensaje_sin_confirmar(self):
        for tipo, estado in (("terminal", "journaled"), ("structured", "unconfirmed")):
            self.resultado(outcome={"kind": tipo, "sessionId": UUID}, prompt={"outcome": estado})
            with self.assertRaises(RuntimeError):
                orca.crear(Path.cwd(), "encargo")
        self.assertEqual(self.run.call_count, 2)

    def test_crear_sin_mensaje(self):
        self.resultado(outcome={"kind": "structured", "sessionId": UUID})
        self.assertEqual(orca.crear(Path.cwd()), SESION)
        self.assertNotIn("--prompt", self.run.call_args.args[0])
        self.run.assert_called_once()

    def test_enviar(self):
        for entrega in ("admitted_submitted", "admitted_queued"):
            self.resultado(status="accepted", receipt=dict(CHAT, requestId="r", delivery=entrega))
            self.assertEqual(orca.enviar(UUID, "otra\nronda"), "r")
            self.assertEqual(self.run.call_args.args[0][2:7],
                             ["send", "--id", SESION, "--text", "otra\nronda"])
        self.assertEqual(self.run.call_count, 2)

    def test_esperar_mismo_envio_hasta_exito(self):
        self.resultado(requestId="r", status="timed_out", stage="queued")
        pendiente = self.run.return_value
        pendiente.returncode = 2
        self.resultado(requestId="r", status="done", outcome="success")
        self.run.side_effect = [pendiente, self.run.return_value]
        self.assertIsNone(orca.esperar("r"))
        self.assertEqual(self.run.call_count, 2)
        for llamada in self.run.call_args_list:
            self.assertEqual(llamada.args[0], [
                "orca de prueba", "agent", "wait", "--request-id", "r",
                "--timeout", "600", "--environment", "local", "--json",
            ])
            self.assertGreater(llamada.kwargs["timeout"], 610)

    def test_esperar_no_confunde_fin_y_exito(self):
        for codigo, estado, resultado, solicitud in (
            (0, "done", "failure", "r"), (0, "done", "success", "otro"),
            (1, "refused", None, "r"), (1, "fenced", None, "r"),
            (1, "unproven", None, "r"), (2, "done", "success", "r"),
        ):
            self.run.reset_mock()
            self.resultado(requestId=solicitud, status=estado, outcome=resultado)
            self.run.return_value.returncode = codigo
            with self.assertRaises(RuntimeError):
                orca.esperar("r")
            self.run.assert_called_once()

    def test_sin_reintentos(self):
        self.resultado(status="refused")
        with self.assertRaises(RuntimeError):
            orca.enviar(SESION, "mensaje")
        self.run.return_value = subprocess.CompletedProcess([], 0, b'{"ok":false,"ok":true}')
        with self.assertRaises(RuntimeError):
            orca.enviar(SESION, "mensaje")
        self.run.side_effect = subprocess.TimeoutExpired([], 60)
        with self.assertRaises(RuntimeError):
            orca.enviar(SESION, "mensaje")
        self.assertEqual(self.run.call_count, 3)

    def test_no_envia_a_si_mismo_ni_admite_opciones(self):
        with patch.dict(os.environ, ORCA_AGENT_SESSION_ID=UUID):
            with self.assertRaises(RuntimeError):
                orca.enviar(SESION, "mensaje")
        with self.assertRaises(ValueError):
            orca.enviar(SESION, "--now")
        self.run.assert_not_called()

    def test_ultima_respuesta(self):
        entradas = [dict(RESPUESTA, text="anterior"), RESPUESTA, {"kind": "tool"}]
        self.resultado(**CHAT, entries=entradas, state="working")
        self.assertEqual(orca.leer(SESION), {"estado": "working", "texto": ""})
        self.resultado(**CHAT, entries=entradas, state="done")
        self.assertEqual(orca.leer(SESION), {"estado": "done", "texto": "Hecho"})

    def test_no_recicla_respuestas(self):
        for estado, ultima in [(None, RESPUESTA), ("done", {"kind": "error"}),
                               ("done", dict(RESPUESTA, role="user"))]:
            self.resultado(**CHAT, entries=[RESPUESTA, ultima], state=estado)
            with self.assertRaises(RuntimeError):
                orca.leer(SESION)
