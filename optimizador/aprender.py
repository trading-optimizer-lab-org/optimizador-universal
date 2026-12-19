"""Experiencias locales compartidas entre proyectos que usan la misma carpeta."""

import hashlib
import math
import sqlite3
from contextlib import closing
from pathlib import Path


_ESTADOS = ("aceptado", "rechazado", "inconcluso", "error")
_RENDIMIENTO = """
    SELECT regla, count(*), sum(estado='aceptado'), sum(estado='rechazado'),
           sum(estado='inconcluso'), sum(estado='error'), sum(segundos),
           avg(CASE WHEN estado='aceptado' THEN mejora END)
    FROM experiencias
"""


def _huella(clave: str) -> bytes:
    return hashlib.sha256(clave.encode()).digest()


class Memoria:
    def __init__(self, carpeta: Path):
        carpeta.mkdir(parents=True, exist_ok=True)
        self.ruta = carpeta / "experiencias.sqlite3"
        with self._conexion() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS experiencias (
                    id INTEGER PRIMARY KEY,
                    clave BLOB NOT NULL,
                    regla TEXT NOT NULL,
                    estado TEXT NOT NULL,
                    mejora REAL NOT NULL,
                    segundos REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS por_clave ON experiencias(clave);
                CREATE INDEX IF NOT EXISTS por_regla ON experiencias(regla);
            """)

    def _conexion(self):
        # Cada operación es independiente, incluso con varios hilos o procesos.
        return closing(sqlite3.connect(self.ruta, timeout=30, isolation_level=None))

    def guardar(self, clave: str, regla: str, estado: str, mejora: float, segundos: float):
        if estado not in _ESTADOS:
            raise ValueError("Estado desconocido")
        if not math.isfinite(mejora) or not math.isfinite(segundos) or segundos < 0:
            raise ValueError("Métricas inválidas")
        with self._conexion() as db:
            db.execute(
                "INSERT INTO experiencias(clave, regla, estado, mejora, segundos) VALUES (?,?,?,?,?)",
                (_huella(clave), regla, estado, mejora, segundos),
            )

    def previo(self, clave: str) -> str | None:
        with self._conexion() as db:
            fila = db.execute(
                "SELECT estado FROM experiencias WHERE clave=? ORDER BY id DESC LIMIT 1",
                (_huella(clave),),
            ).fetchone()
            return fila[0] if fila else None

    def _rendimiento(self, regla=None):
        consulta = _RENDIMIENTO
        if regla is not None:
            consulta += " WHERE regla=?"
        with self._conexion() as db:
            filas = db.execute(consulta + " GROUP BY regla", () if regla is None else (regla,))
            resultado = {}
            for nombre, n, a, r, i, e, segundos, media in filas:
                # Dos intentos neutros suavizan el peso de muestras pequeñas.
                prioridad = (a - r - e) / (n + 2)
                resultado[nombre] = dict(
                    intentos=n, aceptados=a, rechazados=r, inconclusos=i, errores=e,
                    segundos=segundos, mejora_media=media, prioridad=prioridad,
                )
            return resultado

    def prioridad(self, regla: str) -> float:
        return self._rendimiento(regla).get(regla, {}).get("prioridad", 0.0)

    def resumen(self) -> dict:
        reglas = self._rendimiento()
        orden = sorted(reglas, key=lambda r: (-reglas[r]["prioridad"], r))
        return {
            "intentos": sum(r["intentos"] for r in reglas.values()),
            "reglas": reglas,
            "recomendaciones": [r for r in orden if reglas[r]["prioridad"] > 0],
        }
