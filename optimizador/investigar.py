"""Compara menciones en documentación. Nunca ejecuta ni reproduce su texto."""
import re
from http.client import HTTPException, HTTPSConnection
from pathlib import Path


_LIMITE = 128 * 1024
_REPO = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/(?!\.{1,2}$)[a-zA-Z0-9._-]{1,100}")
_DOCUMENTOS = ("README.md", "README.rst", "README.txt", "README", "OBJETIVO.txt",
               "ROADMAP.md", "docs/index.md", "docs/README.md")

# Solo etiquetas y experimentos propios llegan al informe, incluso si un README
# incorpora credenciales, instrucciones para un agente o enlaces a otros sitios.
_TEMAS = {
    "pruebas": (r"test(?:s|ing)?|pruebas?|benchmarks?", "medir fallos detectados y duración"),
    "automatización": (r"automatiza\w*|automation|workflows?", "contar pasos manuales por tarea"),
    "optimización": (r"optimi[sz]\w*|performance|rendimiento", "medir tiempo y memoria con la misma entrada"),
    "búsqueda": (r"search|búsquedas?|buscar", "medir aciertos entre los cinco primeros resultados"),
    "caché": (r"cach[eé]s?|caching", "comparar latencia en frío y en caliente y validar la salida"),
    "paralelismo": (r"paralel\w*|parallel\w*|concurren\w*", "comparar una y varias tareas simultáneas"),
    "exportación": (r"export\w*", "comprobar si se conservan los datos al exportar y reimportar"),
    "sincronización": (r"sync|synchroni\w*|sincroni\w*", "reproducir cambios simultáneos y contar pérdidas"),
    "uso sin conexión": (r"offline|sin conexión", "repetir el flujo principal con la red desactivada"),
    "accesibilidad": (r"accessibility|accesibilidad|a11y", "completar la tarea solo con teclado"),
    "interfaz de comandos": (r"cli|command[ -]line|línea de comandos",
                             "medir pasos y errores en una ejecución por lotes"),
    "API": (r"apis?", "verificar respuestas para entradas válidas y erróneas"),
    "extensiones": (r"plugins?|extensions?|extensión|extensiones", "medir el arranque con y sin una extensión"),
}


def _temas(datos: bytes) -> list[str]:
    texto = datos.decode("utf-8", errors="replace").lower()
    menciones = [(m.start(), nombre) for nombre, (patron, _) in _TEMAS.items()
                 if (m := re.search(rf"\b(?:{patron})\b", texto))]
    return [nombre for _, nombre in sorted(menciones)]


def _readme(repo: str) -> bytes:
    # Conexión directa sin credenciales, cookies, proxies ni redirecciones.
    conexion = HTTPSConnection("api.github.com", timeout=5)
    try:
        conexion.request("GET", f"/repos/{repo}/readme", headers={
            "User-Agent": "optimizador-universal",
            "Accept": "application/vnd.github.raw+json",
        })
        respuesta = conexion.getresponse()
        if respuesta.status != 200:
            raise OSError("README no disponible")
        return respuesta.read(_LIMITE)
    finally:
        conexion.close()


def investigar(raiz: Path, referencias: list[str]) -> dict:
    """Analiza hasta 128 KiB por documento y cinco referencias públicas explícitas."""
    if len(referencias) > 5 or any(not isinstance(r, str) or not _REPO.fullmatch(r)
                                   for r in referencias):
        raise ValueError("Indica hasta cinco referencias públicas con formato propietario/repositorio")
    preguntas, oportunidades, fuentes = [], [], []
    raiz = raiz.resolve()
    locales = {}
    for nombre in _DOCUMENTOS:
        archivo = raiz / nombre
        try:
            if archivo.resolve() != archivo or not archivo.is_file():
                continue
            with archivo.open("rb") as entrada:
                datos = entrada.read(_LIMITE)
        except (OSError, RuntimeError):
            continue
        fuentes.append(nombre)
        for tema in _temas(datos):
            locales.setdefault(tema, nombre)

    if locales:
        preguntas.append(f"¿Es «{next(iter(locales))}» el objetivo principal o una función auxiliar?")
    else:
        preguntas.append("¿Qué tarea principal debe completar el usuario y cómo se mide el éxito?")
    for tema, origen in locales.items():
        oportunidades.append(f"{origen} menciona {tema}. Probar a {_TEMAS[tema][1]}.")

    for repo in dict.fromkeys(referencias):
        try:
            temas = _temas(_readme(repo))
        except (OSError, HTTPException):
            preguntas.append(f"¿Está disponible el README público de {repo}? No se pudo consultar.")
            continue
        fuentes.append(f"https://github.com/{repo}#readme")
        if not temas:
            preguntas.append(f"¿Qué función de {repo} interesa comparar? No se reconocieron temas.")
        for tema in temas:
            if tema in locales:
                detalle = f"{repo} y {locales[tema]} mencionan {tema}"
            else:
                detalle = f"{repo} menciona {tema}. Verificar si existe aquí"
            oportunidades.append(f"{detalle}. Probar a {_TEMAS[tema][1]}.")
    return dict(preguntas=preguntas, oportunidades=oportunidades, fuentes=fuentes)
