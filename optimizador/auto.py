"""Campañas locales reproducibles sobre copias de un proyecto de confianza."""
import argparse
import difflib
import fnmatch
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from aprender import Memoria
from automejora import activo
from descubrir import descubrir
from medir import comparar
from recursos import medir, saturado, turno
from variantes import generar, _EXCLUIR


def huella(*datos):
    h = hashlib.sha256()
    for dato in datos:
        b = dato if isinstance(dato, bytes) else str(dato).encode()
        h.update(len(b).to_bytes(8, "big"))
        h.update(b)
    return h.hexdigest()


def copiar(origen, destino):
    # Git delimita los archivos de trabajo. Sin Git se omiten dependencias y secretos comunes.
    if (origen / ".git").exists():
        salida = subprocess.check_output(["git", "ls-files", "-z"], cwd=origen)
        rutas = (origen / os.fsdecode(s) for s in salida.split(b"\0") if s)
    else:
        def recorrer():
            for carpeta, dirs, archivos in os.walk(origen):
                dirs[:] = [d for d in dirs if d not in {
                    ".git", ".venv", "node_modules", "__pycache__", ".env", ".ssh",
                    ".pytest_cache", "venv", ".optimizador"}]
                for archivo in archivos:
                    yield Path(carpeta) / archivo
        rutas = recorrer()
    hashes = {}
    destino.mkdir()
    for ruta in rutas:
        if ruta.is_symlink() or ruta.resolve() != ruta.absolute():
            raise ValueError(f"Enlace fuera de la instantánea: {ruta.name}")
        if ruta.name.startswith(".env") or not ruta.is_file():
            continue
        rel = ruta.relative_to(origen)
        nueva = destino / rel
        nueva.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ruta, nueva)
        hashes[rel.as_posix()] = huella(nueva.read_bytes(), nueva.stat().st_mode)
    return huella(sorted(hashes.items()))


def comando(argv, cwd, limite):
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise ValueError("Se requiere una lista de argumentos")
    exe = sys.executable if argv[0] == "{python}" else shutil.which(argv[0])
    if not exe:
        raise ValueError(f"No se encuentra {argv[0]}")
    inicio = time.monotonic()
    p = subprocess.run([exe, *argv[1:]], cwd=cwd, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limite)
    if p.returncode:
        raise RuntimeError(f"{argv[0]} terminó con {p.returncode}: "
                           + (p.stderr or p.stdout)[-700:].decode(errors="replace"))
    return p.stdout, (time.monotonic() - inicio) * 1000


def medir_una(carpeta, cfg):
    datos, ms = comando(cfg["medir"], carpeta, cfg.get("timeout", 600))
    salida = json.loads(datos) if cfg.get("json", False) else {}
    if "tiempo_ms" in cfg["reglas"]:
        salida["tiempo_ms"] = ms
    return salida


def pruebas(carpeta, cfg, final=False):
    for argv in cfg["pruebas"] + (cfg.get("final", []) if final else []):
        comando(argv, carpeta, cfg.get("timeout", 600))


def evaluar(base, candidato, cfg, final=False):
    limite = cfg.get("timeout", 600)
    for carpeta in (base, candidato):
        for argv in cfg.get("preparar", []):
            comando(argv, carpeta, limite)
        pruebas(carpeta, cfg, final)
    pares = [[], []]
    for i in range(cfg.get("pares", 5)):
        for lado in (i % 2, 1 - i % 2):
            pares[lado].append(medir_una((base, candidato)[lado], cfg))
    res = comparar(*pares, cfg["reglas"])
    res["muestras"] = pares
    if "tiempo_ms" in cfg["reglas"] and saturado(medir()):
        res.update(estado="inconcluso", motivo="Equipo saturado al cerrar la medición")
    return res


def propuestas(raiz, cfg, prefiltro=False):
    if not cfg.get("generador"):
        for v in generar(raiz, prefiltro):
            # La posición de una línea distingue variantes, pero no la técnica aprendida.
            v["nombre"] = v["nombre"].rsplit("-", 1)[0]
            yield v
        return
    datos, _ = comando(cfg["generador"], raiz, cfg.get("timeout", 600))
    for v in json.loads(datos):
        path = seguro(raiz, v["archivo"], cfg)
        yield dict(nombre=v["nombre"], archivo=v["archivo"], antes=path.read_bytes(),
                   despues=v["contenido"].encode())


def coincide(archivo, patron):
    partes, filtro = Path(archivo).parts, Path(patron).parts
    if Path(patron).anchor or ".." in filtro:
        raise ValueError("El patrón debe ser relativo a la raíz")

    @lru_cache(None)
    def casar(i, j):
        if j == len(filtro):
            return i == len(partes)
        if filtro[j] == "**":
            return casar(i, j + 1) or (i < len(partes) and casar(i + 1, j))
        return (i < len(partes) and fnmatch.fnmatch(partes[i], filtro[j])
                and casar(i + 1, j + 1))
    return casar(0, 0)


def seguro(raiz, archivo, cfg):
    # TEMP puede incluir un alias 8.3 de Windows. Resolver solo la raíz de confianza.
    raiz = raiz.resolve(strict=True)
    p = raiz / archivo
    if (not p.resolve().is_relative_to(raiz) or p.resolve() != p.absolute()
            or not p.is_file() or p.relative_to(raiz).as_posix() != archivo):
        raise ValueError("Ruta de propuesta inválida")
    partes = [s.lower() for s in Path(archivo).parts]
    comandos = cfg.get("pruebas", []) + cfg.get("final", []) + cfg.get("preparar", [])
    comandos += [cfg.get("medir", []), cfg.get("generador", [])[:2]]
    if (any(_EXCLUIR.search(s) for s in partes)
            or any((raiz / arg).resolve() == p.resolve()
                   for argv in comandos for arg in argv if Path(arg).name == p.name)
            or any(s.startswith((".", "test_", "bench", "prueba")) or s in
            {"test", "tests", "__tests__", "spec", "fixtures"} for s in partes)
            or any(t in partes[-1] for t in (".test.", ".spec.", "_test."))
            or not any(coincide(archivo, g) for g in cfg["editar"])
            or any(coincide(archivo, g) for g in cfg.get("proteger", []))):
        raise ValueError(f"Archivo no autorizado para cambios: {archivo}")
    return p


def parche(original, mejor, archivos):
    lineas = []
    for rel in sorted(archivos):
        a, b = [(d / rel).read_bytes().splitlines(True) for d in (original, mejor)]
        for l in difflib.diff_bytes(difflib.unified_diff, a, b,
                                    ("a/" + rel).encode(), ("b/" + rel).encode()):
            lineas.append(l if l.endswith(b"\n") else l + b"\n\\ No newline at end of file\n")
    return b"".join(lineas)


def campana(raiz, cfg, almacen):
    raiz, almacen = raiz.resolve(), almacen.resolve()
    if almacen.is_relative_to(raiz):
        raise ValueError("El almacén debe quedar fuera del proyecto")
    if (not cfg.get("editar") or not cfg.get("pruebas") or not cfg.get("reglas")
            or cfg.get("pares", 5) < 3 or not cfg.get("medir")):
        raise ValueError("Se requieren editar, pruebas, medir, reglas y al menos tres pares")
    almacen.mkdir(parents=True, exist_ok=True)
    memoria = Memoria(almacen)
    salida = almacen / "campanas" / uuid.uuid4().hex
    salida.mkdir(parents=True)
    informe = {"estado": "sin_mejora", "intentos": [], "carpeta": str(salida)}
    def guardar():
        (salida / "informe.json").write_text(json.dumps(informe, indent=2), encoding="utf-8")
    with turno(almacen, timeout=cfg.get("espera", 120)), tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        original, mejor = tmp / "original", tmp / "mejor"
        firma = copiar(raiz, original)
        informe["fuente"] = firma
        shutil.copytree(original, mejor)
        archivos, vistos, provisionales = set(), set(), []
        informe["prefiltro"] = activo(memoria)
        contexto = huella(firma, informe["prefiltro"], json.dumps(cfg, sort_keys=True), sys.version, platform.platform(),
                           platform.node(), *(f.read_bytes() for f in sorted(Path(__file__).parent.glob("*.py"))))
        while True:
            progreso = False
            with tempfile.TemporaryDirectory(dir=tmp) as analisis:
                copia = Path(analisis) / "proyecto"
                shutil.copytree(mejor, copia)
                prioridades = memoria.resumen()["reglas"]
                variantes = sorted(propuestas(copia, cfg, informe["prefiltro"]),
                                   key=lambda x: -prioridades.get(x["nombre"], {}).get("prioridad", 0))
            for v in variantes:
                rel, regla = v["archivo"], v["nombre"]
                try:
                    path = seguro(mejor, rel, cfg)
                except ValueError:
                    if cfg.get("generador"):
                        raise
                    continue
                if rel in archivos or path.read_bytes() != v["antes"] or v["antes"] == v["despues"]:
                    continue
                clave = huella(contexto, parche(original, mejor, archivos), rel, v["despues"])
                if clave in vistos:
                    continue
                vistos.add(clave)
                if cfg.get("entorno") and memoria.previo(clave) == "rechazado":
                    informe["intentos"].append(dict(archivo=rel, regla=regla, estado="ya_rechazado"))
                    continue
                inicio = time.monotonic()
                with tempfile.TemporaryDirectory(dir=tmp) as ronda:
                    a, b = Path(ronda) / "a", Path(ronda) / "b"
                    shutil.copytree(mejor, a)
                    shutil.copytree(mejor, b)
                    (b / rel).write_bytes(v["despues"])
                    try:
                        res = evaluar(a, b, cfg)
                    except (RuntimeError, subprocess.TimeoutExpired) as e:
                        res = dict(estado="error", motivo=str(e))
                duracion = time.monotonic() - inicio
                if res["estado"] == "aceptado":
                    provisionales.append((clave, regla, res["mejora"], duracion))
                else:
                    memoria.guardar(clave, regla, res["estado"], res.get("mejora", 0), duracion)
                informe["intentos"].append(dict(res, archivo=rel, regla=regla, segundos=duracion))
                guardar()
                if res["estado"] == "aceptado":
                    path.write_bytes(v["despues"])
                    archivos.add(rel)
                    progreso = True
                    break
            if not progreso:
                break
        if archivos:
            a, b = tmp / "referencia", tmp / "final"
            shutil.copytree(original, a)
            shutil.copytree(mejor, b)
            try:
                resultado = evaluar(a, b, cfg, final=True)
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                resultado = dict(estado="error", motivo=str(e))
            informe.update(final=resultado, estado=resultado["estado"])
            if resultado["estado"] == "aceptado":
                if copiar(raiz, tmp / "control") != firma:
                    informe["estado"] = "fuente_modificada"
                else:
                    (salida / "mejora.patch").write_bytes(parche(original, mejor, archivos))
            for clave, regla, mejora, duracion in provisionales:
                # Un fallo combinado no demuestra qué propuesta individual lo causó.
                confirmado = informe["estado"] == "aceptado"
                memoria.guardar(clave, regla, "aceptado" if confirmado else "inconcluso",
                                mejora if confirmado else 0, duracion)
        elif not informe["intentos"]:
            informe["estado"] = "sin_propuestas"
        elif any(x["estado"] in ("error", "inconcluso") for x in informe["intentos"]):
            informe["estado"] = "inconcluso"
        guardar()
    return informe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modo", choices=["plan", "optimizar", "memoria", "acciones"])
    parser.add_argument("ruta", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--config", type=Path)
    parser.add_argument("--almacen", type=Path, default=Path.home() / ".optimizador")
    args = parser.parse_args()
    if args.modo == "plan":
        resultado = descubrir(args.ruta.resolve())
    elif args.modo == "memoria":
        args.almacen.mkdir(exist_ok=True, parents=True)
        resultado = Memoria(args.almacen).resumen()
    else:
        if not args.config:
            parser.error("Indica --config con un perfil de confianza")
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
        if args.modo == "acciones":
            from acciones import validar
            args.almacen.mkdir(exist_ok=True, parents=True)
            resultado = validar(cfg, args.almacen / "acciones.jsonl")
        else:
            resultado = campana(args.ruta, cfg, args.almacen)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    if args.modo == "acciones" and resultado.get("ok") is None:
        return 2
    return int(resultado.get("estado") in {"inconcluso", "error", "fuente_modificada", "rechazado"}
               or resultado.get("ok") is False)


if __name__ == "__main__":
    sys.exit(main())
