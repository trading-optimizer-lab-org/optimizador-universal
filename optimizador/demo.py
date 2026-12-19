"""Experimento sintético sobre una función de suma, sin dependencias externas."""
import json
from pathlib import Path
import tempfile

from auto import campana

FUENTE = """def calcular(n):
    total = 0
    for i in range(n):
        total += i
    return total
"""
PRUEBA = ["{python}", "-c", "from calculo import calcular as f; "
          "assert all(f(n)==sum(range(n)) for n in range(-10, 1000))"]
PERFIL = {
    "editar": ["calculo.py"], "pruebas": [PRUEBA], "json": True, "pares": 3,
    "medir": ["{python}", "-c", "import json, pathlib; "
              "print(json.dumps({'bytes':pathlib.Path('calculo.py').stat().st_size}))"],
    "reglas": {"bytes": {"direccion": "min", "objetivo": True, "minimo": 5, "tolerancia": 0}},
}


def preparar(raiz):
    raiz.mkdir()
    (raiz / "calculo.py").write_text(FUENTE, encoding="utf-8")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        raiz = Path(tmp) / "demo"
        preparar(raiz)
        r = campana(raiz, PERFIL, Path.home() / ".optimizador")
        print(json.dumps(r, indent=2))
        raise SystemExit(0 if r["estado"] == "aceptado" else 1)
