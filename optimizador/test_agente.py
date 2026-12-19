import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import agente
import auto


class Generador(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name).resolve()
        self.ruta = "cálculo[id].js"
        (self.raiz / self.ruta).write_bytes(b"return 1 + 1;\r\n")
        (self.raiz / "otro.rs").write_bytes(b"fn f() {}")
        self.cambio = dict(nombre="suma", archivo=self.ruta, contenido="return 2;\r\n")
        self.respuesta = {"propuestas": [self.cambio]}
        self.cli = self.enterContext(patch("agente.shutil.which", return_value="codex"))
        self.run = self.enterContext(patch("agente.subprocess.run", side_effect=self.simular))

    def simular(self, args, **opciones):
        carpeta = Path(opciones["cwd"])
        self.assertNotEqual(carpeta, self.raiz)
        formato = carpeta / args[args.index("--output-schema") + 1]
        self.esquema = json.loads(formato.read_bytes())
        salida = carpeta / args[args.index("--output-last-message") + 1]
        salida.write_bytes(json.dumps(self.respuesta).encode())
        return subprocess.CompletedProcess(args, 0)

    def test_cli(self):
        argv = ["--objetivo", "optimizar", "--archivo=" + self.ruta]
        with patch("agente.Path.cwd", return_value=self.raiz), patch("sys.stdout", io.StringIO()) as out:
            agente.main(argv)
        self.assertEqual(json.loads(out.getvalue()), [self.cambio])
        cfg = dict(generador=["{python}", "agente.py", *argv], editar=["*.js"])
        with patch("auto.comando", return_value=(out.getvalue().encode(), 0)):
            propuesta, = auto.propuestas(self.raiz, cfg)
        self.assertEqual(propuesta["despues"], self.cambio["contenido"].encode())
        args = self.run.call_args.args[0]
        self.assertEqual(args[:7], ["codex", "exec", "--sandbox", "read-only",
                                   "--ephemeral", "--skip-git-repo-check", "-c"])
        self.assertEqual(args[7], "approval_policy=never")
        self.assertEqual(args[-1], "-")
        prompt = self.run.call_args.kwargs["input"].decode()
        self.assertEqual(json.loads(prompt.split("\n", 1)[1]),
                         dict(objetivo="optimizar", archivos={self.ruta: "return 1 + 1;\r\n"}))
        item = self.esquema["properties"]["propuestas"]["items"]
        self.assertEqual(item["properties"]["archivo"]["enum"], [self.ruta])

    def test_varios_lenguajes_sin_cambios(self):
        self.respuesta = {"propuestas": []}
        self.assertEqual(agente.generar(self.raiz, "optimizar", [self.ruta, "otro.rs"]), [])

    def test_rechaza_entradas_antes_de_invocar(self):
        for ruta in ("../otro.rs", str(self.raiz / self.ruta), ".env", "test_a.py"):
            with self.subTest(ruta=ruta), self.assertRaises(ValueError):
                agente.generar(self.raiz, "optimizar", [ruta])
        self.run.assert_not_called()

    def test_rechaza_respuestas(self):
        for respuesta in ([], {"propuestas": {}},
                          {"propuestas": [dict(self.cambio, archivo="otro.rs")]},
                          {"propuestas": [dict(self.cambio, contenido=1)]}):
            self.respuesta = respuesta
            with self.subTest(respuesta=respuesta), self.assertRaises(ValueError):
                agente.generar(self.raiz, "optimizar", [self.ruta])

    def test_error_cli(self):
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([], 3)
        with self.assertRaisesRegex(RuntimeError, "código 3"):
            agente.generar(self.raiz, "optimizar", [self.ruta])
