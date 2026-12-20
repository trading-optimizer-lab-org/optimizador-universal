"""Acceso local a chats de Orca. Cada operación se intenta una sola vez."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys


def _cli():
    if os.getenv("ORCA_CLI_COMMAND"):
        return os.environ["ORCA_CLI_COMMAND"]
    if os.getenv("ORCA_DEV_REPO_ROOT"):
        return "orca-dev"
    if sys.platform.startswith("linux") and not os.getenv("ORCA_TERMINAL_HANDLE"):
        return "orca-ide"
    return "orca"


def _sin_duplicados(pares):
    datos = dict(pares)
    if len(datos) != len(pares):
        raise ValueError("Claves repetidas en la respuesta de Orca")
    return datos


_ESPERA = 600  # Máximo de agent wait. La CLI añade otros 10 s de margen.


def _ejecutar(accion, *argumentos, cwd=None):
    try:
        proceso = subprocess.run(
            [_cli(), "agent", accion, *argumentos, "--environment", "local", "--json"],
            cwd=cwd, capture_output=True, timeout=_ESPERA + 30 if accion == "wait" else 60,
            stdin=subprocess.DEVNULL,
        )
        respuesta = json.loads(proceso.stdout, object_pairs_hook=_sin_duplicados)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Orca {accion} sin confirmar ({type(exc).__name__})") from None
    if (not isinstance(respuesta, dict) or respuesta.get("ok") is not True
            or not isinstance(respuesta.get("result"), dict)):
        raise RuntimeError(f"Orca {accion} sin confirmar (código {proceso.returncode})")
    resultado = respuesta["result"]
    if accion == "wait":
        esperado = {"done": 0, "timed_out": 2}.get(resultado.get("status"), 1)
    else:
        esperado = 0
    if proceso.returncode != esperado:
        raise RuntimeError(f"Orca {accion} sin confirmar (código {proceso.returncode})")
    return resultado


def _id(valor):
    if not isinstance(valor, str) or not re.fullmatch(
        r"(?:orca_session_id:)?[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", valor
    ):
        raise RuntimeError("Identificador de chat Orca inválido")
    uuid = valor.removeprefix("orca_session_id:").lower()
    if uuid == os.getenv("ORCA_AGENT_SESSION_ID", "").removeprefix("orca_session_id:").lower():
        raise RuntimeError("La sesión de destino coincide con la de origen")
    return "orca_session_id:" + uuid


def _mensaje(texto):
    if not texto.strip() or texto.startswith("-") or "\0" in texto:
        raise ValueError("Mensaje vacío o incompatible con la CLI de Orca")
    return texto


def crear(raiz: Path, texto: str | None = None) -> str:
    """Para esperar el primer turno, crea sin texto y usa enviar y esperar.

    El mensaje incluido en launch no genera el requestId que exige agent wait.
    """
    ruta = raiz.resolve(strict=True)
    argumentos = () if texto is None else ("--prompt", _mensaje(texto))
    lanzamiento = _ejecutar(
        "launch", "--worktree", f"path:{ruta}", "--agent", "codex", "--surface", "chat",
        "--model", "gpt-6.3-astra", "--effort", "medium", *argumentos, cwd=ruta,
    )
    destino = lanzamiento.get("outcome")
    mensaje = lanzamiento.get("prompt")
    confirmado = (mensaje is None if texto is None
                  else isinstance(mensaje, dict) and mensaje.get("outcome") == "journaled")
    if isinstance(destino, dict) and destino.get("kind") == "structured" and confirmado:
        return _id(destino.get("sessionId"))
    raise RuntimeError("Orca no confirmó la creación del segundo chat solicitado")


def enviar(id: str, texto: str) -> str:
    sesion = _id(id)
    resultado = _ejecutar("send", "--id", sesion, "--text", _mensaje(texto))
    recibo = resultado.get("receipt")
    if (resultado.get("status") != "accepted" or not isinstance(recibo, dict)
            or recibo.get("kind") != "chat" or _id(recibo.get("orcaSessionId")) != sesion
            or not isinstance(recibo.get("requestId"), str) or not recibo["requestId"].strip()
            or recibo.get("delivery") not in ("admitted_submitted", "admitted_queued")):
        raise RuntimeError("Orca no confirmó el envío al chat solicitado")
    return recibo["requestId"]


def esperar(request_id: str) -> None:
    """Espera el turno del envío confirmado sin reenviar ni consultar el historial."""
    if not isinstance(request_id, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]*", request_id):
        raise ValueError("Identificador de envío Orca inválido")
    while True:
        resultado = _ejecutar("wait", "--request-id", request_id, "--timeout", str(_ESPERA))
        if resultado.get("requestId") != request_id:
            raise RuntimeError("La espera de Orca no corresponde al envío")
        estado = resultado.get("status")
        if estado == "timed_out":
            continue
        if estado == "done" and resultado.get("outcome") == "success":
            return
        raise RuntimeError(f"Turno de Orca sin respuesta confirmada ({estado})")


def leer(id: str) -> dict:
    sesion = _id(id)
    resultado = _ejecutar("read", sesion, "--limit", "100")
    estado = resultado.get("state")
    entradas = resultado.get("entries")
    if (resultado.get("kind") != "chat" or _id(resultado.get("orcaSessionId")) != sesion
            or estado not in ("working", "done") or not isinstance(entradas, list)):
        raise RuntimeError("Historial o estado de Orca sin confirmar")
    if estado == "working":
        return {"estado": estado, "texto": ""}
    for entrada in reversed(entradas):
        if not isinstance(entrada, dict) or entrada.get("kind") == "error":
            break
        if entrada.get("kind") == "message":
            if entrada.get("role") == "user":
                break
            if entrada.get("role") == "assistant":
                texto = entrada.get("text")
                if isinstance(texto, str) and texto.strip():
                    return {"estado": estado, "texto": texto}
                break
    raise RuntimeError("Orca terminó sin respuesta confirmada en el último turno")
