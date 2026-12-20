"""Inventario estático y acotado. Solo salen cifras y textos predefinidos."""

import json
import os
import re
import stat
import tomllib
from itertools import islice
from pathlib import Path


_ENTRADAS = 10_000
_BYTES = 8 * 1024 * 1024
_POR_ARCHIVO = 256 * 1024
_IGNORAR = {"node_modules", "vendor", "__pycache__", "dist", "build", "target", "venv"}
_FUENTES = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".rs", ".go",
            ".java", ".cs", ".cpp", ".c", ".rb", ".php", ".vue", ".swift", ".kt"}
_SCRIPTS = {
    "bench": "latencia_p95_ms", "benchmark": "latencia_p95_ms",
    "build": "tiempo_compilacion_ms", "lint": "avisos_lint",
    "test": "fallos_pruebas", "coverage": "cobertura_porcentaje",
    "e2e": "fallos_e2e", "typecheck": "errores_tipos",
}


def _enlace(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _archivos(raiz: Path, medidas: dict):
    pendientes = [raiz]
    restantes = _ENTRADAS
    while pendientes:
        carpeta = pendientes.pop()
        try:
            with os.scandir(carpeta) as entradas:
                lote = list(islice(entradas, restantes + 1))
        except OSError:
            medidas["lecturas_omitidas"] += 1
            continue
        if len(lote) > restantes:
            medidas["inventario_truncado"] = 1
            lote.pop()
        restantes -= len(lote)
        for entrada in sorted(lote, key=lambda e: e.name):
            nombre = entrada.name.lower()
            if nombre.startswith(".") or nombre in _IGNORAR:
                continue
            try:
                info = entrada.stat(follow_symlinks=False)
            except OSError:
                medidas["lecturas_omitidas"] += 1
                continue
            if _enlace(info):
                continue
            ruta = Path(entrada.path)
            if stat.S_ISDIR(info.st_mode):
                pendientes.append(ruta)
            elif stat.S_ISREG(info.st_mode):
                yield ruta, info.st_size
        if not restantes and pendientes:
            medidas["inventario_truncado"] = 1
            return


def _manifiesto(nombre: str, texto: str, medidas: dict, propuestas: set) -> None:
    if nombre == "package.json":
        datos = json.loads(texto)
        grupos = ("dependencies", "devDependencies", "optionalDependencies")
        if not isinstance(datos, dict) or any(
            not isinstance(datos.get(k, {}), dict) for k in (*grupos, "scripts")
        ):
            raise ValueError
        dependencias = set().union(*(datos.get(k, {}) for k in grupos))
        scripts = datos.get("scripts", {})
    elif nombre == "pyproject.toml":
        datos = tomllib.loads(texto).get("project", {})
        if not isinstance(datos, dict) or not isinstance(datos.get("dependencies", []), list):
            raise ValueError
        dependencias = datos.get("dependencies", [])
        scripts = datos.get("scripts", {})
        if not isinstance(scripts, dict):
            raise ValueError
    else:
        dependencias = [s for s in texto.splitlines() if re.match(r"\s*[\w]", s)]
        scripts = {}
    medidas["dependencias_declaradas"] += len(dependencias)
    for clave, valor in scripts.items():
        if isinstance(valor, str) and valor.strip() and "Error: no test specified" not in valor:
            for parte in clave.lower().split(":"):
                if parte in _SCRIPTS:
                    propuestas.add(_SCRIPTS[parte])


def analizar(raiz: Path) -> dict:
    """Cuenta señales observadas, sin ejecutar scripts ni estimar tiempos o precios."""
    raiz = raiz.absolute()
    for componente in (*reversed(raiz.parents), raiz):
        info = componente.lstat()
        if _enlace(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Se necesita un directorio sin enlaces.")
    m = dict(archivos_fuente=0, bytes_fuente=0, archivos_prueba=0, documentos=0,
             fuentes_mas_500_lineas=0, dependencias_declaradas=0,
             lecturas_omitidas=0, inventario_truncado=0)
    oportunidades, propuestas = [], set()
    disponibles = _BYTES
    for ruta, tamano in _archivos(raiz, m):
        nombre, extension = ruta.name.lower(), ruta.suffix.lower()
        if extension in {".md", ".rst", ".adoc"} or nombre in {"readme", "readme.txt"}:
            m["documentos"] += 1
        if extension in _FUENTES:
            m["archivos_fuente"] += 1
            m["bytes_fuente"] += tamano
            partes = re.split(r"[/._-]", ruta.relative_to(raiz).as_posix().lower())
            if {"test", "tests", "spec", "pruebas"} & set(partes):
                m["archivos_prueba"] += 1
            if {"bench", "benchmark", "benchmarks"} & set(partes):
                propuestas.add("latencia_p95_ms")
        elif nombre not in {"package.json", "pyproject.toml", "requirements.txt"}:
            continue
        if tamano > min(disponibles, _POR_ARCHIVO):
            m["lecturas_omitidas"] += 1
            continue
        disponibles -= tamano
        try:
            with ruta.open("rb") as archivo:
                texto = archivo.read(tamano).decode("utf-8-sig")
            if extension in _FUENTES:
                if len(texto.splitlines()) > 500:
                    m["fuentes_mas_500_lineas"] += 1
                if re.search(r"\b(openai|anthropic|prompt_tokens|completion_tokens)\b", texto, re.I):
                    propuestas.update(("tokens_por_peticion", "coste_por_peticion"))
            else:
                _manifiesto(nombre, texto, m, propuestas)
        except (OSError, ValueError, RecursionError, OverflowError):
            m["lecturas_omitidas"] += 1
    if m["archivos_fuente"]:
        propuestas.update(("tiempo_ms", "memoria_pico_mb"))
        if not m["documentos"]:
            oportunidades.append("Revisar la documentación de uso. No se detectaron guías.")
        if not m["archivos_prueba"] and "fallos_pruebas" not in propuestas:
            oportunidades.append("Comprobar si existen pruebas para los casos principales.")
    if m["archivos_prueba"]:
        propuestas.update(("fallos_pruebas", "tiempo_pruebas_ms"))
    if m["fuentes_mas_500_lineas"]:
        oportunidades.append("Revisar la cohesión de los archivos de más de 500 líneas.")
    if m["dependencias_declaradas"]:
        oportunidades.append("Comprobar qué dependencias declaradas se utilizan.")
        propuestas.add("bytes_instalacion")
    if "coste_por_peticion" in propuestas:
        oportunidades.append("Contrastar el consumo de tokens con la tarifa aplicable.")
    if "latencia_p95_ms" in propuestas:
        oportunidades.append("Comparar el percentil 95 de latencia con una carga estable.")
    if m["lecturas_omitidas"] or m["inventario_truncado"]:
        oportunidades.append("Inventario parcial. Revisar los límites y los archivos ilegibles.")
    return {"mediciones": m, "oportunidades": oportunidades, "propuestas": sorted(propuestas)}
