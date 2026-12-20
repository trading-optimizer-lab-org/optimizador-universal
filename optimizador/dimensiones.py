"""Propuestas de medición basadas en indicios locales. No ejecuta el proyecto."""

import json
import re
import tomllib
from pathlib import Path


_BASE = (
    # Identificador, nombre, ámbito, prioridad, prueba propuesta y métrica.
    ("rendimiento", "Rendimiento", "motor", 75, "Procesar un lote fijo tras calentar el sistema", "operaciones_s"),
    ("velocidad", "Velocidad", "motor", 80, "Repetir la primera operación en frío", "latencia_p95_ms"),
    ("cpu", "CPU", "motor", 65, "Sumar tiempo de CPU por lote", "cpu_ms"),
    ("ram", "RAM", "motor", 70, "Registrar memoria máxima durante el lote", "memoria_pico_mb"),
    ("disco", "Disco", "producto", 55, "Medir la copia mínima de entrega", "tamano_bytes"),
    ("red", "Red", "red", 70, "Reproducir intercambios con un servidor local", "bytes_transferidos"),
    ("energia", "Energía", "motor", 45, "Medir energía del lote descontando el reposo", "julios_lote"),
    ("costes", "Costes", "servicio", 60, "Aplicar tarifas configuradas al consumo del escenario", "coste_por_tarea"),
    ("precision", "Precisión", "producto", 95, "Contrastar casos con resultados de referencia", "discrepancias"),
    ("seguridad", "Seguridad defensiva", "producto", 100, "Verificar permisos mínimos de entrega", "permisos_sobrantes"),
    ("privacidad", "Privacidad", "producto", 100, "Buscar datos señuelo en salidas públicas", "filtraciones"),
    ("arquitectura", "Arquitectura", "codigo", 60, "Comprobar ciclos entre módulos", "ciclos"),
    ("calidad_codigo", "Calidad del código", "codigo", 65, "Revisar el código con las reglas del proyecto", "avisos"),
    ("errores", "Gestión de errores", "motor", 90, "Probar entradas vacías y formatos inválidos", "errores_no_controlados"),
    ("estabilidad", "Estabilidad", "motor", 90, "Repetir el escenario con la misma semilla", "fallos_intermitentes"),
    ("escalabilidad", "Escalabilidad", "motor", 60, "Duplicar la carga y comparar tiempos", "ratio_tiempo_2x"),
    ("diseno", "Diseño", "visual", 55, "Revisar capturas en tamaños de pantalla extremos", "solapamientos"),
    ("ux", "Experiencia de usuario", "interfaz", 70, "Completar la tarea principal desde cero", "pasos_por_tarea"),
    ("accesibilidad", "Accesibilidad", "interfaz", 85, "Completar el recorrido con teclado y lector", "bloqueos"),
    ("compatibilidad", "Compatibilidad", "producto", 75, "Abrir la entrega en los entornos admitidos", "entornos_fallidos"),
    ("funciones", "Funciones", "producto", 95, "Validar los casos de aceptación publicados", "casos_incumplidos"),
    ("integracion", "Integración", "codigo", 80, "Validar contratos entre componentes", "contratos_rotos"),
    ("ia", "Inteligencia artificial", "ia", 80, "Evaluar respuestas sobre un conjunto etiquetado", "aciertos_pct"),
    ("documentacion", "Documentación", "producto", 65, "Seguir la guía desde un entorno limpio", "pasos_sin_documentar"),
    ("pruebas", "Pruebas", "producto", 90, "Cruzar requisitos críticos y casos reproducibles", "requisitos_sin_prueba"),
    ("distribucion", "Distribución", "producto", 70, "Verificar la entrega en un entorno limpio", "archivos_ausentes"),
    ("recuperacion", "Recuperación", "motor", 85, "Interrumpir una tarea aislada y reanudarla", "recuperacion_ms"),
    ("competencia", "Competencia", "producto", 35, "Comparar tiempos con una alternativa de referencia", "ratio_tiempo_referencia"),
    ("innovacion", "Innovación", "producto", 30, "Probar un prototipo en tareas antes pendientes", "tareas_nuevas_resueltas"),
)

_EXTRAS = (
    ("cli", "Línea de comandos", "cli", 75, "Contrastar ayuda y opciones admitidas", "opciones_sin_ayuda"),
    ("web", "Carga web", "web", 70, "Medir el primer renderizado local sin caché", "fcp_ms"),
    ("api", "API", "api", 85, "Validar respuestas simuladas contra el esquema", "respuestas_invalidas"),
    ("sql", "Persistencia SQL", "sql", 85, "Restaurar una copia sintética y comparar filas", "filas_perdidas"),
    ("contenedores", "Contenedores", "contenedor", 60, "Medir las capas de la imagen de entrega", "imagen_mb"),
    ("tokens", "Consumo de IA", "ia", 65, "Contar tokens de una conversación de referencia", "tokens_por_tarea"),
)

_INDICIOS = {
    "producto": "archivos de producto, datos o documentación",
    "motor": "código o contenido web",
    "codigo": "fuentes o manifiestos de software",
    "visual": "componentes visuales",
    "interfaz": "interfaz visual o de consola",
    "red": "servicios o clientes de red",
    "servicio": "servicios, modelos o contenedores",
    "ia": "modelos o dependencias de IA",
    "web": "archivos o componentes web",
    "cli": "puntos de entrada de consola",
    "api": "esquemas o bibliotecas de API",
    "sql": "archivos o dependencias SQL",
    "contenedor": "configuración de contenedores",
}
_OMITIR = {"node_modules", "vendor", "venv", "__pycache__", "dist", "build", "target", "coverage"}
_FUENTES = set(".py .js .mjs .cjs .ts .go .rs .java .kt .swift .c .cpp .cs .rb .php .sh .ps1 .dart".split())


def _dependencias(archivo: Path) -> set[str]:
    try:
        with archivo.open("rb") as f:
            contenido = f.read(512 * 1024).decode("utf-8-sig")
        if archivo.name.lower() == "package.json":
            paquete = json.loads(contenido)
            if isinstance(paquete, dict) and isinstance(paquete.get("dependencies"), dict):
                return set(paquete["dependencies"])
            return set()
        lineas = contenido.splitlines()
        if archivo.name.lower() == "pyproject.toml":
            proyecto = tomllib.loads(contenido).get("project")
            lineas = proyecto.get("dependencies") if isinstance(proyecto, dict) else None
            if not isinstance(lineas, list):
                return set()
        return {m[1].lower() for linea in lineas if isinstance(linea, str)
                and (m := re.match(r"\s*([\w.-]+)", linea))}
    except (OSError, ValueError, RecursionError):
        return set()


def _detectar(raiz: Path) -> set[str]:
    senales = set()
    deps = set()
    for carpeta, subdirs, archivos in raiz.walk():
        subdirs[:] = [d for d in subdirs if not d.startswith(".") and d.lower() not in _OMITIR
                      and not (carpeta / d).is_junction()]
        for archivo in archivos:
            ruta = carpeta / archivo
            if archivo.startswith(".") or ruta.is_symlink() or not ruta.is_file():
                continue
            nombre, ext = archivo.lower(), ruta.suffix.lower()
            if ext in _FUENTES or nombre in {"package.json", "pyproject.toml", "requirements.txt",
                                               "cargo.toml", "go.mod", "pom.xml"}:
                senales.add("codigo")
            if nombre in {"package.json", "requirements.txt", "pyproject.toml"}:
                deps.update(_dependencias(ruta))
            if ext in {".md", ".rst", ".txt", ".pdf", ".csv", ".parquet", ".xlsx"}:
                senales.add("producto")
            if ext in {".html", ".htm", ".css", ".jsx", ".tsx", ".vue", ".svelte"}:
                senales.add("web")
                if ext not in {".html", ".htm", ".css"}:
                    senales.add("codigo")
            if ext in {".sql", ".sqlite", ".sqlite3"}:
                senales.add("sql")
            if ext in {".onnx", ".gguf", ".safetensors"}:
                senales.add("ia")
            if ruta.stem.lower() in {"openapi", "swagger"} or nombre in {"api.py", "server.js"}:
                senales.add("api")
            if ruta.stem.lower() in {"cli", "__main__"} and ext in _FUENTES:
                senales.add("cli")
            if nombre in {"dockerfile", "compose.yaml", "compose.yml", "docker-compose.yml"}:
                senales.add("contenedor")
    for ambito, nombres in {
        "ia": {"openai", "anthropic", "transformers", "torch", "tensorflow", "ollama"},
        "web": {"react", "vue", "next", "svelte"},
        "api": {"fastapi", "express", "flask", "django"},
        "red": {"requests", "httpx", "axios", "aiohttp"},
        "sql": {"sqlalchemy", "psycopg", "pg", "sqlite3"},
        "cli": {"click", "typer", "commander"},
    }.items():
        if deps & nombres:
            senales.add(ambito)
    for ambito, origenes in (
        ("visual", {"web"}), ("interfaz", {"visual", "cli"}), ("red", {"api"}),
        ("servicio", {"red", "ia", "contenedor"}), ("motor", {"codigo", "web", "sql", "api", "ia"}),
        ("producto", {"motor", "contenedor"}),
    ):
        if senales & origenes:
            senales.add(ambito)
    return senales


def catalogo(raiz: Path) -> dict:
    """Conserva las áreas generales y añade pruebas específicas según los indicios."""
    raiz = raiz.resolve(strict=True)
    if not raiz.is_dir():
        raise NotADirectoryError(raiz)
    senales = _detectar(raiz)
    filas = _BASE + tuple(fila for fila in _EXTRAS if fila[2] in senales)
    resultado = {}
    for clave, nombre, ambito, prioridad, prueba, metrica in sorted(filas, key=lambda f: -f[3]):
        aplica = ambito in senales
        prefijo = "Hay indicios de " if aplica else "No se detectaron indicios de "
        resultado[clave] = dict(nombre=nombre, prueba=prueba, metrica=metrica, prioridad=prioridad,
                                aplicable=aplica, motivo=prefijo + _INDICIOS[ambito] + ".")
    return resultado
