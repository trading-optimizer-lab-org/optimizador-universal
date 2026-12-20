"""Comprobación de solo lectura de una campaña total del kit externo."""

import hashlib
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .cambios import version
else:
    from cambios import version


def _exigir(condicion, motivo):
    if not condicion:
        raise ValueError(motivo)


def _estado(raiz, control):
    salida = subprocess.check_output(
        ["node", str(control.resolve(strict=True)), "estado"], cwd=raiz,
        stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30,
    )
    return json.loads(salida)


def _ruta(base, nombre):
    _exigir(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,80}", nombre), "Nombre inválido")
    ruta = base / nombre
    _exigir(ruta.resolve(strict=True) == ruta, "Enlace en la campaña")
    return ruta


def _leer(base, nombre):
    return json.loads(_ruta(base, nombre).read_text(encoding="utf-8-sig"))


def _normalizar(texto):
    return " ".join(texto.lower().split())


def _ronda(base, h, fase, v):
    carpeta = _ruta(base, h["token"])
    _exigir(Path(h["dir"]) == carpeta and "anulada" not in h, "Ronda inválida")
    recibo = _leer(carpeta, "recibo.json")
    r = recibo["r"]
    _exigir(recibo["fase"] == fase and recibo["fecha"] == h["fecha"]
            and r == _leer(carpeta, "informe.json"), "Recibo incoherente")
    _exigir(h["version"] == v and h["veredicto"] == "APTO" and h["agente"].strip()
            and all(r[k] == h[k] for k in ("token", "agente", "version", "veredicto", "desafio")),
            "APTO ajeno a la ronda o a la versión")
    pruebas = r["pruebas"]
    _exigir(all(r[k] == [] for k in ("hallazgos", "limites", "mejoras"))
            and all(p["estado"] == "PASA" for p in pruebas)
            and {"mision", "hostil", "seguridad", "friccion", "integracion"}
            <= {p["dimension"] for p in pruebas}, "Cobertura insuficiente")
    misiones = [_normalizar(m) for m in r["misionesExploradas"]]
    casos = [_normalizar(p["caso"]) for p in pruebas]
    _exigir(len(set(misiones)) >= 3 and misiones == h["misiones"] and casos == h["casos"],
            "Misiones o casos incoherentes")
    archivos = [p["archivo"] for p in pruebas]
    entorno = r["entornoReal"]
    if entorno["capa"] == "no-aplica":
        _exigir(len(entorno["motivo"].strip()) >= 15, "Falta justificar el entorno")
    else:
        _exigir(entorno["capa"] in ("capa1", "capa2", "capa3", "cli-limpio")
                and entorno["superficies"], "Entorno inválido")
        archivos.append(entorno["archivo"])
    _exigir(len(r["eficiencia"]) >= 2, "Faltan mediciones")
    archivos.extend(m["archivo"] for m in r["eficiencia"])
    huellas = []
    for nombre in archivos:
        ruta = _ruta(carpeta, nombre)
        _exigir(nombre.lower() != "informe.json" and ruta.is_file() and ruta.stat().st_size,
                "Evidencia inválida")
        with ruta.open("rb") as f:
            huellas.append(hashlib.file_digest(f, "sha256").hexdigest())
    _exigir(huellas == recibo["evidence"] == h["evidencia"], "Evidencia modificada")
    return [p["flujo"] for p in pruebas]


def comprobar(raiz: Path, control: Path) -> dict:
    """Requiere un control.mjs de confianza. Nunca abre ni evalúa rondas."""
    try:
        raiz = Path(raiz).resolve(strict=True)
        s = _estado(raiz, Path(control))
        _exigir(Path(s["root"]) == raiz, "La campaña pertenece a otra raíz")
        fase = s["fase"]
        if fase != "APROBADO":
            return {"aprobado": False, "estado": fase, "motivo": "Campaña sin aprobar"}
        _exigir(s["modo"] == "total" and s["racha"] == 2 and s["pendientes"] == []
                and s["activa"] is None, "Se requiere campaña total cerrada sin pendientes")
        historial = s["historial"]
        _exigir(len(historial) == s["n"] >= 2, "Historial incompleto")
        primera, ultima = historial[-2:]
        _exigir(ultima["final"] is True and primera["token"] != ultima["token"]
                and all(_normalizar(ultima["agente"]) != _normalizar(h.get("agente") or "")
                        for h in historial[:-1]), "Falta un probador final independiente")
        base = Path(s["dir"])
        _exigir(base.is_absolute() and base == _ruta(base.parent, s["uid"]),
                "Directorio de campaña inválido")
        for h, fase in ((primera, "CONFIRMAR"), (ultima, "APROBADO")):
            flujos = _ronda(base, h, fase, s["version"])
            _exigir(len(flujos) == len(set(flujos)) and sorted(flujos) == sorted(s["flujos"]),
                    "Flujos incompletos")
        _exigir(_normalizar(primera["desafio"]) != _normalizar(ultima["desafio"])
                and all(set(ultima[k]) - set(primera[k]) for k in ("casos", "misiones", "evidencia")),
                "La ronda final repite la anterior")
        _exigir(s["version"] == version(raiz), "La versión aprobada ya no está vigente")
        return {"aprobado": True, "estado": "APROBADO", "version": s["version"], "campana": s["uid"]}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        return {"aprobado": False, "estado": "INVALIDO", "motivo": str(exc)}
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        return {"aprobado": False, "estado": "ERROR", "motivo": str(exc)}
