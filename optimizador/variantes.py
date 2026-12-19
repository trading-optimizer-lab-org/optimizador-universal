"""Hipótesis locales para validar en una copia del proyecto."""
import ast
import os
from pathlib import Path
import re
import stat


_EXCLUIR = re.compile(
    r"(^|[._-])(tests?|specs?|pruebas?|__tests__|fixtures?|mocks?|e2e|conftest|"
    r"bench\w*|medic\w*|medir|perf\w*|metrics?|measure\w*|profil\w*|"
    r"config\w*|settings|setup|coverage|dist|build|vendor|node_modules|venv|"
    r"memoria|optimizador|min)([._-]|$)", re.I)


def _admitido(ruta):
    if ruta.name.startswith(".") or _EXCLUIR.search(ruta.name):
        return False
    info = ruta.lstat()
    return (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _llamada(nodo, nombre):
    return (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name)
            and nodo.func.id == nombre and not nodo.keywords)


def _python(datos, prefiltro=False):
    # Las reglas actuales exigen un nodo For. En ASCII su palabra clave es literal.
    if prefiltro and datos.isascii() and b"for" not in datos and b"coding" not in datos:
        return
    arbol = ast.parse(datos)
    lineas = datos.split(b"\n")
    offsets = [0]
    for linea in lineas:
        offsets.append(offsets[-1] + len(linea) + 1)

    def tramo(n):
        return offsets[n.lineno-1] + n.col_offset, offsets[n.end_lineno-1] + n.end_col_offset

    def codigo(n):
        a, b = tramo(n)
        return datos[a:b]

    for nodo in ast.walk(arbol):
        # Evitar materializar todos los enteros antes de recorrerlos.
        if isinstance(nodo, ast.For):
            llamada = nodo.iter
            if (_llamada(llamada, "list") and len(llamada.args) == 1
                    and _llamada(llamada.args[0], "range") and b"#" not in codigo(llamada)):
                yield "iterar-range", *tramo(llamada), codigo(llamada.args[0])
        if not isinstance(nodo, ast.FunctionDef) or len(nodo.body) < 3:
            continue
        inicial, bucle, retorno = nodo.body[-3:]
        if not (isinstance(inicial, ast.Assign) and len(inicial.targets) == 1
                and isinstance(inicial.targets[0], ast.Name)
                and isinstance(inicial.value, ast.Constant)
                and type(inicial.value.value) is int and inicial.value.value == 0
                and isinstance(bucle, ast.For) and isinstance(bucle.target, ast.Name)
                and _llamada(bucle.iter, "range") and not bucle.orelse
                and len(bucle.body) == 1 and isinstance(retorno, ast.Return)):
            continue
        suma = bucle.body[0]
        total, indice = inicial.targets[0].id, bucle.target.id
        if (total != indice and isinstance(suma, ast.AugAssign)
                and isinstance(suma.op, ast.Add) and isinstance(suma.target, ast.Name)
                and suma.target.id == total and isinstance(suma.value, ast.Name)
                and suma.value.id == indice and isinstance(retorno.value, ast.Name)
                and retorno.value.id == total
                and not any(isinstance(n, ast.Name) and n.id in (total, indice)
                            for n in ast.walk(bucle.iter))):
            a, b = tramo(inicial)[0], tramo(retorno)[1]
            if b"#" not in datos[a:b]:
                yield "sumar-range", a, b, b"return sum(" + codigo(bucle.iter) + b")"


# Sin analizador JS, admitir solo sentencias completas de forma conocida.
_UNICOS = re.compile(
    rb"^[ \t]*return[ \t]+(?P<expr>(?:Array\.from\((?P<uno>new Set\([\w$]+\))\)"
    rb"|\[\.\.\.(?P<dos>new Set\([\w$]+\))\])\.length);[ \t]*\r?$", re.M)
_CONTIENTE = re.compile(
    rb"^[ \t]*return[ \t]+(?P<expr>(?P<cadena>'[a-zA-Z0-9 ]*'|\"[a-zA-Z0-9 ]*\")"
    rb"\.indexOf\((?P<valor>'[\w ]*'|\"[\w ]*\")\)"
    rb"[ \t]*(?:!==[ \t]*-1|>=[ \t]*0|>[ \t]*-1));[ \t]*\r?$", re.M)


def _javascript(datos):
    if any(marca in datos for marca in (bytes([96]), b"/*", b"\\\n", b"\\\r")):
        return
    for m in _UNICOS.finditer(datos):
        yield "contar-unicos", *m.span("expr"), (m["uno"] or m["dos"]) + b".size"
    for m in _CONTIENTE.finditer(datos):
        yield ("buscar-includes", *m.span("expr"),
               m["cadena"] + b".includes(" + m["valor"] + b")")


def generar(raiz: Path, prefiltro=False):
    """Genera en orden estable sin ejecutar ni escribir el código de entrada."""
    for carpeta, subdirs, archivos in os.walk(raiz):
        base = Path(carpeta)
        subdirs[:] = sorted(d for d in subdirs if _admitido(base / d))
        for nombre in sorted(archivos):
            ruta = base / nombre
            if ruta.suffix not in (".py", ".js", ".cjs", ".mjs") or not _admitido(ruta):
                continue
            with ruta.open("rb") as f:
                datos = f.read(512 * 1024 + 1)
            if len(datos) > 512 * 1024 or datos.startswith(b"\xef\xbb\xbf"):
                continue
            relativo = ruta.relative_to(raiz).as_posix()
            try:
                datos.decode("utf-8")
                cambios = _python(datos, prefiltro) if ruta.suffix == ".py" else _javascript(datos)
                for regla, a, b, cambio in cambios:
                    yield dict(nombre=f"{regla}-{a}", archivo=relativo, antes=datos,
                               despues=datos[:a] + cambio + datos[b:])
            except (SyntaxError, UnicodeError, RecursionError):
                continue
