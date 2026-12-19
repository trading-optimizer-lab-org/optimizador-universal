"""Compara mediciones intercaladas por posición, conservando el signo de la mejora."""

import math
from fractions import Fraction
from statistics import median


def _numero(valor, campo):
    if type(valor) not in (int, float) or not 0 <= valor < math.inf:
        raise ValueError(f"{campo} debe ser un número finito no negativo")
    return valor


def _cambio(a, b, nombre, signo):
    if not isinstance(a, dict) or not isinstance(b, dict):
        raise ValueError("Cada muestra debe ser un diccionario")
    antes = _numero(a.get(nombre), nombre)
    despues = _numero(b.get(nombre), nombre)
    if antes == despues:
        return 0.0
    if antes == 0:
        raise ValueError(f"{nombre} sin porcentaje definido desde cero")
    try:
        # Compara umbrales decimales sin redondear dos veces el porcentaje.
        cambio = float(signo * 100 * (Fraction(str(despues)) / Fraction(str(antes)) - 1))
    except OverflowError as error:
        raise ValueError(f"Porcentaje fuera de rango en {nombre}") from error
    if not math.isfinite(cambio):
        raise ValueError(f"Porcentaje fuera de rango en {nombre}")
    return cambio


def comparar(base: list[dict], candidato: list[dict], reglas: dict) -> dict:
    """Una mayoría debe alcanzar el mínimo y ningún par exceder la tolerancia."""
    if not base or len(base) != len(candidato):
        raise ValueError("Se necesitan parejas completas")
    detalle = {}
    objetivos = []
    rechazo = duda = False
    for nombre, regla in reglas.items():
        if not isinstance(nombre, str) or not nombre or not isinstance(regla, dict):
            raise ValueError("Regla inválida")
        direccion = regla.get("direccion")
        objetivo = regla.get("objetivo")
        if direccion not in ("min", "max") or type(objetivo) is not bool:
            raise ValueError(f"Dirección u objetivo inválido en {nombre}")
        tolerancia = _numero(regla.get("tolerancia"), "tolerancia")
        minimo = _numero(regla.get("minimo"), "minimo")
        signo = 1 if direccion == "max" else -1
        cambios = [_cambio(a, b, nombre, signo) for a, b in zip(base, candidato)]
        mejora = median(cambios)
        if not math.isfinite(mejora):
            raise ValueError(f"Mediana fuera de rango en {nombre}")
        regresiones = sum(x < -tolerancia for x in cambios)
        favorables = sum(x > 0 and x >= minimo for x in cambios)
        detalle[nombre] = dict(mejora=mejora, cambios=cambios,
                               regresiones=regresiones, favorables=favorables)
        rechazo |= regresiones * 2 > len(base)
        duda |= regresiones > 0
        if objetivo:
            objetivos.append(mejora)
            duda |= favorables * 2 <= len(base)
    if len(objetivos) != 1:
        raise ValueError("Se requiere exactamente una métrica objetivo")
    estado = "rechazado" if rechazo else "inconcluso" if duda else "aceptado"
    return dict(estado=estado, mejora=objetivos[0], detalle=detalle)
