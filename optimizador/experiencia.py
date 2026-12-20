"""Recomendaciones locales por rol. Solo exportar() escribe fuera del almacén."""

import math
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile


def _identificador(valor: str) -> str:
    if not isinstance(valor, str) or not re.fullmatch(r"[\w.:+/-]{1,128}", valor):
        raise ValueError("Se requiere un identificador de rol o modelo")
    return valor


def registrar(almacen: Path, rol: str, modelo: str, exito: bool,
              segundos: float, tokens: int | None = None) -> None:
    """Acumula métricas sin conservar tareas, respuestas ni eventos individuales."""
    _identificador(rol)
    _identificador(modelo)
    if type(exito) is not bool:
        raise ValueError("El resultado debe ser booleano")
    if type(segundos) not in (int, float) or not math.isfinite(segundos) or segundos < 0:
        raise ValueError("Duración inválida")
    if tokens is not None and (type(tokens) is not int or not 0 <= tokens < 2**63):
        raise ValueError("Cantidad de tokens inválida")
    almacen.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(almacen / "perfiles.sqlite3")) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS perfiles (
                rol TEXT, modelo TEXT, intentos INTEGER, exitos INTEGER,
                segundos REAL, tokens INTEGER, con_tokens INTEGER,
                PRIMARY KEY (rol, modelo)
            )
        """)
        db.execute("""
            INSERT INTO perfiles VALUES (?, ?, 1, ?, ?, ?, ?)
            ON CONFLICT(rol, modelo) DO UPDATE SET
                intentos = intentos + 1,
                exitos = exitos + excluded.exitos,
                segundos = segundos + excluded.segundos,
                tokens = tokens + excluded.tokens,
                con_tokens = con_tokens + excluded.con_tokens
        """, (rol, modelo, exito, segundos, tokens or 0, tokens is not None))


def _perfiles(almacen: Path) -> list[sqlite3.Row]:
    ruta = almacen / "perfiles.sqlite3"
    if not ruta.exists():
        return []
    with closing(sqlite3.connect(ruta)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='perfiles'").fetchone():
            return []
        return db.execute("SELECT * FROM perfiles ORDER BY rol, modelo").fetchall()


def recomendar(almacen: Path, rol: str, permitidos: list[str]) -> str:
    """Prioriza éxito suavizado con Laplace, luego coste por acierto y orden dado."""
    _identificador(rol)
    if not permitidos or not isinstance(permitidos, list):
        raise ValueError("Faltan modelos permitidos")
    datos = {p["modelo"]: p for p in _perfiles(almacen) if p["rol"] == rol}

    def puntuacion(modelo: str) -> tuple[float, float, float]:
        p = datos.get(_identificador(modelo))
        if p is None:
            return 0.5, -math.inf, -math.inf
        n, aciertos = p["intentos"], p["exitos"]
        calidad = (aciertos + 1) / (n + 2)
        if not aciertos:
            return calidad, -math.inf, -math.inf
        # Una medición parcial de tokens no equivale a coste cero.
        coste = p["tokens"] / aciertos if p["con_tokens"] == n else math.inf
        return calidad, -p["segundos"] / aciertos, -coste

    return max(permitidos, key=puntuacion)


def exportar(almacen: Path, raiz: Path) -> Path:
    """Genera a petición una nota local nueva con agregados por rol y modelo."""
    notas = raiz.resolve() / "memoria" / "notas"
    if notas.resolve() != notas:
        raise ValueError("La carpeta de notas contiene enlaces")
    filas = [
        "# Experiencia de perfiles", "", f"confirmada: {date.today().isoformat()}",
        "fuente: métricas agregadas del optimizador local", "",
        "| Rol | Modelo | Éxitos/intentos | Segundos totales | Tokens medidos | Intentos con tokens |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for p in _perfiles(almacen):
        tokens = p["tokens"] if p["con_tokens"] else "sin datos"
        filas.append(
            f"| {_identificador(p['rol'])} | {_identificador(p['modelo'])} | "
            f"{p['exitos']}/{p['intentos']} | {p['segundos']:.3f} | "
            f"{tokens} | {p['con_tokens']} |"
        )
    notas.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=notas, delete=False,
                            prefix="experiencia-perfiles-", suffix=".md") as nota:
        nota.write("\n".join(filas) + "\n")
        return Path(nota.name)
