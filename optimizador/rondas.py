"""Puente de DIRECTOR con el registro opcional del probador total."""
import json
from pathlib import Path
import subprocess
import tempfile


def _kit(raiz, control, orden, *args):
    try:
        proceso = subprocess.run(
            ["node", str(control.resolve(strict=True)), orden, *args],
            cwd=raiz, capture_output=True, encoding="utf-8", check=False,
        )
        if proceso.returncode:
            raise ValueError(f"{orden} ({proceso.returncode}) {proceso.stderr.strip()}")
        datos = json.loads(proceso.stdout)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"No se pudo ejecutar control.mjs {orden}. {error}") from error
    if not isinstance(datos, dict) or not datos.get("fase"):
        raise ValueError(f"Respuesta inválida de control.mjs {orden}")
    return datos


def _activa(estado):
    if (estado.get("modo") != "total" or estado["fase"] != "EN_PRUEBA"
            or not estado.get("activa")):
        raise ValueError("No hay una ronda activa en modo total")
    return estado["activa"]


def abrir(raiz: Path, control: Path, objetivo: str, proposito: str,
          flujos: list[str], version: str) -> dict:
    if len(version.strip()) < 6:
        raise ValueError("Se necesita una versión identificable")
    if not flujos or len(set(flujos)) != len(flujos):
        raise ValueError("Faltan flujos o hay IDs repetidos")
    estado = _kit(raiz, control, "estado")
    fase = estado["fase"]
    plan = dict(modo="total", objetivo=objetivo, proposito=proposito)
    if fase in ("PAUSA", "DETENIDO"):
        raise ValueError(f"Campaña en {fase}")
    if fase == "APROBADO" and estado.get("version") == version:
        raise ValueError("Campaña ya aprobada para esta versión")
    if fase in ("SIN_INICIAR", "APROBADO"):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "plan.json"
            ruta.write_text(json.dumps(dict(plan, flujos=flujos)), encoding="utf-8")
            estado = _kit(raiz, control, "iniciar", str(ruta))
    elif any(estado.get(k) != v for k, v in plan.items()):
        raise ValueError("La campaña actual tiene otro modo, objetivo o propósito")
    else:
        nuevos = [f for f in flujos if f not in estado["flujos"]]
        if nuevos:
            if estado.get("activa"):
                raise ValueError("Solo se pueden añadir flujos entre rondas")
            estado = _kit(raiz, control, "ampliar", *nuevos)

    reutilizada = bool(estado.get("activa"))
    if reutilizada:
        # «estado» usa otros nombres que las respuestas de las órdenes de escritura.
        estado = dict(campana=estado["uid"], carpeta=estado["dir"], ronda=estado["n"],
                      **{k: estado[k] for k in ("fase", "modo", "racha", "pendientes",
                                                "activa", "latido")})
    else:
        estado = _kit(raiz, control, "abrir", version)
    activa = _activa(estado)
    if activa["version"] != version:
        raise ValueError("La versión cambió durante la ronda. Detén al probador y anula la ronda.")
    informe = Path(activa["dir"]) / "informe.json"
    guias = control.resolve().parent / "guias"
    encargo = (
        f"Actúa como probador independiente en un único subagente nativo sin contexto previo. "
        f"No abras chats visibles ni delegues. Prueba {raiz.resolve()} en modo total. "
        f"Propósito del producto: {proposito}. Objetivo: {objetivo}. "
        f"Lee {guias / 'informe.md'} y sigue el formato del kit. "
        f"Comprueba la versión {version} y completa la plantilla {informe} "
        f"con tu ID real comunicado por DIRECTOR, conservando el token y la versión. "
        f"Revisa los pendientes {estado['pendientes']} y registra evidencias junto al informe. "
        "Explora al menos tres misiones y cubre misión, hostil, seguridad, fricción e integración. "
        "Documenta el entorno real, dos mediciones de eficiencia y cualquier límite. "
        "No modifiques el producto ni gestiones la campaña. Usa datos de prueba aislados. "
        "Si falta acceso o autorización, documenta el bloqueo."
    )
    if activa["final"]:
        encargo += " En la confirmación aporta desafío, misión, caso y evidencia nuevos."
    return dict(estado, encargo=encargo, informe=str(informe), reutilizada=reutilizada)


def _verificar(raiz, control, campana, token):
    estado = _kit(raiz, control, "estado")
    activa = _activa(estado)
    if campana is None and token is None:
        return activa, ()
    if not campana or not token or campana != estado["uid"] or token != activa["token"]:
        raise ValueError("La campaña o el token de ronda no coinciden")
    return activa, (campana, token)


def vincular(raiz: Path, control: Path, agente: str, *, campana=None, token=None) -> dict:
    _, identidad = _verificar(raiz, control, campana, token)
    return _kit(raiz, control, "asignar", agente, *identidad)


def recibir(raiz: Path, control: Path, version: str, *, campana=None, token=None) -> dict:
    activa, identidad = _verificar(raiz, control, campana, token)
    if activa["version"] != version:
        raise ValueError("La versión cambió durante la ronda")
    estado = _kit(raiz, control, "evaluar", version, *identidad)
    recibo = Path(activa["dir"]) / "recibo.json"
    try:
        informe = json.loads(recibo.read_text(encoding="utf-8"))["r"]
        if any(informe[k] != activa[k] for k in ("token", "version", "agente")):
            raise ValueError("El recibo no corresponde a la ronda evaluada")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Ronda evaluada, revisa el recibo {recibo}. {error}") from error
    return dict(estado, recibo=str(recibo), informe=informe)
