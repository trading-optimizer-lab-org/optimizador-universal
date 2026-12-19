"""Elige localmente si compensa filtrar fuentes antes de construir el árbol de Python."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

from aprender import Memoria
from medir import comparar
from recursos import turno
from variantes import _python

REGLA = "prefiltro-python"
OBJETIVO = {"ms": dict(direccion="min", objetivo=True, minimo=5, tolerancia=2)}


def firma():
    return hashlib.sha256(Path(__file__).with_name("variantes.py").read_bytes()
                          + Path(__file__).read_bytes() + sys.version.encode()
                          + platform.machine().encode()).hexdigest()


def activo(memoria):
    return memoria.previo(firma()) == "aceptado"


def corpus():
    for i in range(120):
        fuente = f"def funcion_{i}(x):\n    return x * {i}\n" * 8
        if i % 7 == 0:
            fuente += "for n in list(range(150)): pass\n"
        if i % 11 == 0:
            fuente += "def suma(n):\n    s = 0\n    for x in range(n):\n        s += x\n    return s\n"
        yield fuente.encode()


def comparar_filtro(fuentes):
    base, candidato = [], []
    def pasada(filtro):
        inicio = time.perf_counter_ns()
        salida = [list(_python(f, prefiltro=filtro)) for f in fuentes]
        return salida, {"ms": (time.perf_counter_ns() - inicio) / 1e6}
    for i in range(7):
        a, b = bool(i % 2), not bool(i % 2)
        resultados = {a: pasada(a), b: pasada(b)}
        if resultados[False][0] != resultados[True][0]:
            return dict(estado="rechazado", mejora=0, motivo="Propuestas diferentes")
        base.append(resultados[False][1])
        candidato.append(resultados[True][1])
    return comparar(base, candidato, OBJETIVO)


def calibrar(almacen):
    with turno(almacen):
        inicio = time.monotonic()
        r = comparar_filtro(list(corpus()))
        Memoria(almacen).guardar(firma(), REGLA, r["estado"], r["mejora"], time.monotonic() - inicio)
        return r


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--almacen", type=Path, default=Path.home() / ".optimizador")
    r = calibrar(p.parse_args().almacen)
    print(json.dumps(r, indent=2))
    if r.get("motivo"):
        raise SystemExit(1)
