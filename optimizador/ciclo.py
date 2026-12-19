"""Coordina campañas de varios proyectos y comprobaciones de revisiones públicas."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import time

from acciones import validar
from auto import campana, comando, descubrir, turno


def perfil(raiz):
    plan = descubrir(raiz)
    pruebas = plan["pruebas"]
    if not pruebas:
        raise ValueError("No se detectó una prueba. Define un perfil explícito.")
    return dict(editar=["**/*.py", "**/*.js", "**/*.mjs", "**/*.cjs"],
                pruebas=pruebas, medir=pruebas[0],
                reglas={"tiempo_ms": dict(direccion="min", objetivo=True,
                                          minimo=5, tolerancia=3)})


def ejecutar(tareas, almacen):
    almacen.mkdir(parents=True, exist_ok=True)
    destinos = {}
    resultados = []
    # Los trabajos públicos son independientes de las propuestas privadas.
    with ThreadPoolExecutor() as pool:
        for t in tareas:
            if "acciones" in t:
                cfg = t["acciones"]
                clave = json.dumps(cfg, sort_keys=True)
                if clave not in destinos:
                    destinos[clave] = pool.submit(validar, cfg, almacen / "acciones.jsonl")
        for t in tareas:
            raiz = Path(t["ruta"]).resolve(strict=True)
            fila = {"proyecto": raiz.name}
            resultados.append(fila)
            try:
                if "perfil" in t:
                    cfg = t["perfil"] if t["perfil"] != "auto" else perfil(raiz)
                    fila["campana"] = campana(raiz, cfg, almacen)
                if "acciones" in t:
                    r = destinos[json.dumps(t["acciones"], sort_keys=True)].result()
                    fila["acciones"] = r
                    if r["ruta"] == "local" and t.get("local"):
                        with turno(almacen):
                            inicio = time.monotonic()
                            for argv in t["local"]:
                                comando(argv, raiz, t.get("timeout", 1800))
                            fila["acciones"] = dict(r, ok=True, alcance="copia local",
                                                   duracion_s=time.monotonic() - inicio)
                    if fila["acciones"].get("ok") is not True:
                        fila["error"] = "Validación fallida o pendiente"
                if "campana" not in fila and "acciones" not in fila:
                    fila["error"] = "Falta perfil o acciones"
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                fila["error"] = str(exc)
    return resultados


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archivo", type=Path)
    p.add_argument("--almacen", type=Path, default=Path.home() / ".optimizador")
    args = p.parse_args()
    tareas = json.loads(args.archivo.read_text(encoding="utf-8-sig"))
    for t in tareas:
        t["ruta"] = str(args.archivo.resolve().parent / t["ruta"])
    res = ejecutar(tareas, args.almacen)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    raise SystemExit(int(any("error" in r or r.get("campana", {}).get("estado") in
                             ("rechazado", "inconcluso", "error", "fuente_modificada") for r in res)))
