"""Entrada local para proyectos de confianza. Sin --ejecutar solo inspecciona."""
import argparse
import json
from pathlib import Path
import sys

from auto import descubrir
from automejora import calibrar, firma
from aprender import Memoria
from ciclo import ejecutar


def preparar(ruta, config=None):
    raiz = Path(ruta).resolve(strict=True)
    plan = descubrir(raiz)
    tarea = {"ruta": str(raiz), "perfil": "auto"}
    if config is not None:
        tarea["perfil"] = json.loads(config.read_text(encoding="utf-8-sig"))
    return plan, tarea


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rutas", nargs="+", type=Path)
    parser.add_argument("--perfil", type=Path)
    parser.add_argument("--ejecutar", action="store_true", help="Ejecutar pruebas de confianza en copias")
    parser.add_argument("--almacen", type=Path, default=Path.home() / ".optimizador")
    args = parser.parse_args()
    planes, tareas = zip(*(preparar(p, args.perfil) for p in dict.fromkeys(
        ruta.resolve(strict=True) for ruta in args.rutas)))
    if not args.ejecutar:
        print(json.dumps(planes, ensure_ascii=False, indent=2))
        return 0
    memoria = Memoria(args.almacen)
    if memoria.previo(firma()) is None:
        calibrar(args.almacen)
    resultados = ejecutar(tareas, args.almacen)
    print(json.dumps(resultados, ensure_ascii=False, indent=2))
    return int(any("error" in r or r["campana"]["estado"] != "aceptado" for r in resultados))


if __name__ == "__main__":
    sys.exit(main())
