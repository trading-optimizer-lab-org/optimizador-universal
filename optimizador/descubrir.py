"""Inspección estática. Los comandos propuestos requieren revisión antes de usarlos."""

import argparse
import json
from pathlib import Path


def _node(raiz: Path, avisos: list[str]) -> tuple[str, list[list[str]]]:
    fichero = raiz / "package.json"
    try:
        paquete = json.loads(fichero.read_text(encoding="utf-8-sig"))
        if not isinstance(paquete, dict) or not isinstance(paquete.get("scripts", {}), dict):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        avisos.append("Revisar el package.json ilegible o inválido.")
        return "node", []
    gestores = {"pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun",
                "bun.lockb": "bun", "package-lock.json": "npm"}
    gestor = str(paquete.get("packageManager", "")).split("@")[0]
    if gestor not in gestores.values():
        gestor = next((g for f, g in gestores.items() if (raiz / f).is_file()), "npm")
    pruebas = []
    for clave in ("test", "typecheck", "lint"):
        script = paquete.get("scripts", {}).get(clave)
        if isinstance(script, str) and script.strip() and "Error: no test specified" not in script:
            pruebas.append([gestor, "run", clave])
    return ("browsen" if paquete.get("name") == "browsen-workspace" else "node"), pruebas


def descubrir(raiz: Path) -> dict:
    """Devuelve sugerencias relativas a la raíz, sin importar ni lanzar código del proyecto."""
    raiz = raiz.resolve(strict=True)
    if not raiz.is_dir():
        raise NotADirectoryError(str(raiz))
    tipos, pruebas, oportunidades = [], [], []
    metricas = ["tiempo_ms", "memoria_pico_mb", "fallos"]
    if (raiz / "package.json").is_file():
        tipo, scripts = _node(raiz, oportunidades)
        tipos.append(tipo)
        pruebas.extend(scripts)
        if tipo == "browsen":
            metricas.extend(["tokens", "latencia_ms", "cambios_de_foco"])
            if (raiz / "scripts/bench/bucle-eval.mjs").is_file():
                oportunidades.append("Medir con node scripts/bench/bucle-eval.mjs --perfil micro "
                                     "y después rapido. El perfil completo usa Chrome real.")
    if (raiz / "certeza.py").is_file() and (raiz / "herramientas/bucle_eval.py").is_file():
        tipos.append("certeza")
        pruebas.append(["python", "-m", "pytest", "-q", "tests"])
        oportunidades.append("Medir con python herramientas/bucle_eval.py --perfil rapido "
                             "y validar con el perfil completo en aislamiento.")
        metricas.extend(["tokens_arranque", "sistema.cli_lex_wall_ms",
                         "sistema.worker_warm_wall_ms", "calidad_busqueda"])
    elif any((raiz / f).is_file() for f in ("pyproject.toml", "requirements.txt", "setup.py",
                                            "pytest.ini")) or any(raiz.glob("*.py")):
        tipos.append("python")
        pruebas.append(["python", "-m", "pytest", "-q"])
        oportunidades.append("Confirmar la disponibilidad de pytest en el entorno del proyecto.")
    if (raiz / "configurar.mjs").is_file() and (raiz / "pruebas/comprobar.mjs").is_file():
        tipos.append("probador")
        pruebas.append(["node", "pruebas/comprobar.mjs"])
        oportunidades.append("Medir el coste de configurar y retirar el kit en un directorio temporal.")
    for archivo, tipo, comando in (
        ("Cargo.toml", "rust", ["cargo", "test"]),
        ("go.mod", "go", ["go", "test", "./..."]),
        ("pom.xml", "maven", ["mvn", "test"]),
    ):
        if (raiz / archivo).is_file():
            tipos.append(tipo)
            pruebas.append(comando)
    if not pruebas:
        oportunidades.append("Identificar una prueba reproducible antes de optimizar.")
    elif not oportunidades:
        oportunidades.append("Comparar el tiempo y la memoria de las pruebas con y sin caché.")
    return {"nombre": raiz.name, "tipo": "+".join(tipos) or "desconocido",
            "pruebas": pruebas, "oportunidades": oportunidades, "metricas": metricas}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raiz", type=Path, nargs="?", default=Path.cwd())
    try:
        print(json.dumps(descubrir(parser.parse_args().raiz), indent=2))
    except OSError as error:
        parser.error(str(error))
