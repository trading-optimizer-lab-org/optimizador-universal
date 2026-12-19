"""Compara tiempos de extremo a extremo para una revisión ya pública."""

import json
import math
import time
from collections import deque
from pathlib import Path
from statistics import median

if __package__:
    from . import recursos, remoto
else:
    import recursos
    import remoto


def _segundos(valor):
    return type(valor) in (int, float) and 0 <= valor < math.inf


def _muestras(historial: Path, destino: dict):
    recientes = deque(maxlen=5)
    try:
        with historial.open(encoding="utf-8") as archivo:
            for linea in archivo:
                try:
                    dato = json.loads(linea)
                except ValueError:
                    continue
                if (isinstance(dato, dict) and dato.get("destino") == destino
                        and _segundos(dato.get("duracion_s"))):
                    recientes.append(dato["duracion_s"])
    except FileNotFoundError:
        pass
    return recientes


def decidir(config: dict, historial: Path) -> dict:
    """Recomienda una ruta sin lanzar pruebas."""
    if config.get("portable") is not True:
        return dict(ruta="local", motivo="portabilidad no confirmada")
    destino = {k: config.get(k) for k in ("repo", "workflow", "ref")}
    if (not all(isinstance(v, str) and v for v in destino.values())
            or not destino["repo"].startswith("trading-optimizer-lab-org/")):
        raise ValueError("Destino de Actions no admitido")
    cola = config.get("cola_local_s", 0)
    if not all(_segundos(v) for v in (config.get("local_s"), cola, config.get("remoto_s"))):
        raise ValueError("Los tiempos deben ser segundos finitos y no negativos")
    muestras = _muestras(historial, destino)
    local = config["local_s"] + cola
    estimado = median(muestras) if muestras else config["remoto_s"]
    ruta, motivo = "local", "menor o igual tiempo local"
    if estimado < local:
        ruta, motivo = "remoto", "menor tiempo remoto"
    elif recursos.saturado(recursos.medir()):
        ruta, motivo = "remoto", "liberar el equipo saturado"
    return dict(ruta=ruta, motivo=motivo, local_total_s=local, remoto_s=estimado,
                muestras=len(muestras), destino=destino)


def validar(config: dict, historial: Path) -> dict:
    """La ruta local queda pendiente. Actions solo valida el SHA indicado."""
    resultado = decidir(config, historial)
    if resultado["ruta"] == "local":
        return dict(resultado, ok=None)
    destino = resultado["destino"]
    inicio = time.monotonic()
    prueba = remoto.ejecutar(destino["repo"], destino["workflow"], destino["ref"])
    duracion = time.monotonic() - inicio
    resultado.update(prueba, duracion_s=duracion, alcance="solo el SHA remoto")
    if prueba["ok"]:
        try:
            historial.parent.mkdir(parents=True, exist_ok=True)
            with historial.open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(dict(destino=destino, duracion_s=duracion)) + "\n")
        except OSError as exc:
            resultado["aviso"] = f"No se guardó la duración en el historial local ({exc.errno})"
    return resultado
