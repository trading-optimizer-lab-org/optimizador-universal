"""Comprobaciones locales de confianza y revisiones públicas independientes."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

import acciones
import auto
import descubrir
import recursos


_ERRORES = (OSError, ValueError, RuntimeError, TypeError, OverflowError,
            KeyError, subprocess.SubprocessError)


def _locales(raiz, almacen, perfil, evidencia):
    explicitas = "pruebas" in perfil
    pruebas = perfil["pruebas"] if explicitas else descubrir.descubrir(raiz)["pruebas"]
    if not isinstance(pruebas, list) or not pruebas:
        raise ValueError("Faltan pruebas locales. Configura pruebas con una lista de comandos.")
    if not explicitas and all(cmd[1:] in (["run", "lint"], ["run", "typecheck"])
                              for cmd in pruebas):
        evidencia["error"] = "Se detectaron controles estáticos sin pruebas locales."
    with recursos.turno(almacen, timeout=perfil.get("espera", 120)):
        for argv in pruebas:
            fila = dict(argv=argv, ok=False)
            evidencia["locales"].append(fila)
            try:
                _, ms = auto.comando(argv, raiz, perfil.get("timeout", 600))
                fila.update(ok=True, duracion_ms=ms)
            except _ERRORES as exc:
                fila["error"] = str(exc)


def _publica(config, historial):
    try:
        return acciones.validar(config, historial)
    except _ERRORES as exc:
        return dict(ok=False, error=str(exc))


def verificar(raiz: Path, almacen: Path, perfil: dict) -> dict:
    """Ejecuta código de confianza. Una revisión pública solo acredita su SHA."""
    evidencia = dict(locales=[], publicas=[])
    destinos = {}
    pendientes = []
    with ThreadPoolExecutor() as pool:
        try:
            publicas = perfil.get("publicas", [])
            if not isinstance(publicas, list):
                raise ValueError("publicas debe ser una lista")
            for config in publicas:
                if not isinstance(config, dict):
                    raise ValueError("Configuración pública inválida")
                clave = (config.get("portable") is True, config.get("repo"),
                         config.get("workflow"), config.get("ref"))
                if clave not in destinos:
                    destinos[clave] = pool.submit(_publica, config, almacen / "acciones.jsonl")
                pendientes.append(destinos[clave])
        except _ERRORES as exc:
            evidencia["publicas"].append(dict(ok=False, error=str(exc)))
        try:
            _locales(raiz, almacen, perfil, evidencia)
        except _ERRORES as exc:
            evidencia["error"] = str(exc)
        evidencia["publicas"].extend(f.result() for f in pendientes)

    locales = evidencia["locales"]
    ok = ("error" not in evidencia and bool(locales) and all(f["ok"] for f in locales)
          and all(r.get("ok") is True or (r.get("ruta") == "local" and r.get("ok") is None)
                  for r in evidencia["publicas"]))
    return dict(ok=ok, evidencia=evidencia)
