"""Detección local de cambios en el árbol de trabajo de una campaña."""

import hashlib
import math
import os
from pathlib import Path
import subprocess
import time


_OMITIR = {
    ".git", ".ssh", "memoria", ".paseo-probador", ".optimizador",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
    ".venv", "venv", "node_modules", ".tox", ".next", "build", "dist",
    "target", "coverage", ".coverage", "htmlcov", "artefactos", "artifacts",
    "mediciones", ".ds_store", "thumbs.db",
    ".aws", ".azure", ".gnupg", ".kube", ".netrc", "_netrc", ".npmrc",
    ".pypirc", ".git-credentials", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    "credentials", "secrets", ".secrets",
}


def _excluido(nombre):
    nombre = nombre.casefold()
    return nombre in _OMITIR or nombre.startswith((
        ".env", "credentials.", "secrets.", ".secrets.", "service-account.",
    )) or nombre.endswith((
        ".pyc", ".pyo", ".tmp", ".log", ".pem", ".key", ".p12", ".pfx", ".jks",
    ))


def _error(error):
    raise error


def _rutas(raiz):
    if any((carpeta / ".git").exists() for carpeta in (raiz, *raiz.parents)):
        try:
            salida = subprocess.check_output(
                ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
                cwd=raiz,
            )
        except FileNotFoundError as error:
            raise RuntimeError("Se necesita Git para enumerar el repositorio") from error
        for nombre in set(salida.split(b"\0")):
            if nombre:
                yield raiz / os.fsdecode(nombre)
    else:
        for carpeta, dirs, archivos in raiz.walk(on_error=_error):
            dirs[:] = [d for d in dirs if not _excluido(d)
                       and not (carpeta / d).is_junction()]
            for archivo in archivos:
                yield carpeta / archivo


def archivos_proyecto(raiz: Path):
    """Selecciona los archivos locales para la huella y las copias de una raíz resuelta."""
    for ruta in sorted(_rutas(raiz)):
        rel = ruta.relative_to(raiz)
        if any(_excluido(p) for p in rel.parts):
            continue
        # Git puede enumerar ficheros borrados o bajo un directorio sustituido por un enlace.
        if ruta.resolve() != ruta or not ruta.is_file():
            continue
        yield ruta


def version(raiz: Path) -> str:
    """Calcula el SHA-256 de rutas, permisos y contenido, independiente del índice."""
    raiz = Path(raiz).resolve(strict=True)
    h = hashlib.sha256()
    for ruta in archivos_proyecto(raiz):
        rel = ruta.relative_to(raiz)
        with ruta.open("rb") as f:
            modo = os.fstat(f.fileno()).st_mode
            contenido = hashlib.file_digest(f, "sha256").digest()
        h.update(os.fsencode(rel.as_posix()) + b"\0")
        h.update(modo.to_bytes(4, "big"))
        h.update(contenido)
    return h.hexdigest()


def esperar_cambio(raiz: Path, anterior: str, intervalo: float = 15) -> str:
    """Devuelve una versión distinta tras dos lecturas consecutivas iguales."""
    if not math.isfinite(intervalo) or intervalo <= 0:
        raise ValueError("El intervalo debe ser positivo y finito")
    candidata = None
    while True:
        try:
            actual = version(raiz)
        except FileNotFoundError:
            # Un guardado atómico puede retirar el fichero entre listado y apertura.
            if not Path(raiz).is_dir():
                raise
            actual = None
        if actual and actual != anterior and actual == candidata:
            return actual
        candidata = actual
        time.sleep(intervalo)
