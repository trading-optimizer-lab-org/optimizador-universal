"""Comprueba la cobertura y la coherencia de un informe ya recogido."""


def _texto(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def _nota(valor: object) -> bool:
    return type(valor) in (float, int) and 0 <= valor <= 100


def _revisar_lista(campo: str, elementos: object, pendientes: list[str]) -> None:
    if not isinstance(elementos, list):
        pendientes.append(f"Se requiere una lista de {campo}")
        return
    for indice, item in enumerate(elementos):
        referencia = f"{campo}[{indice}]"
        if not isinstance(item, dict) or not item:
            pendientes.append(f"{referencia}: registro inválido")
            continue
        if campo == "mejoras":
            if type(item.get("material")) is not bool:
                pendientes.append(f"{referencia}: falta indicar si es material")
                continue
            if not item["material"]:
                continue
        if item.get("estado") != "resuelto" or not _texto(item.get("evidencia")):
            pendientes.append(f"{referencia}: falta acreditar la resolución")


def evaluar(catalogo: dict, informe: dict) -> dict:
    """Exige evidencia para cada prueba aplicable, sin promediar fallos.

    Cada hallazgo y mejora material exige estado resuelto con evidencia.
    Las mejoras indican su importancia con el booleano material.
    El resultado puede incluir puntuacion con antes y despues de 0 a 100,
    evidencia_antes y la evidencia actual del propio resultado. Se comprueba
    que estén documentadas las dos medidas sin ejecutar ni abrir referencias.
    """
    pendientes = []
    puntuaciones = {}
    if not isinstance(catalogo, dict):
        catalogo = {}
    if not isinstance(informe, dict):
        informe = {}
    resultados = informe.get("resultados")
    if not isinstance(resultados, dict):
        pendientes.append("Se requiere un diccionario de resultados")
        resultados = {}
    for campo in ("hallazgos", "mejoras"):
        _revisar_lista(campo, informe.get(campo), pendientes)

    for clave in resultados:
        if clave not in catalogo:
            pendientes.append(f"{clave}: resultado fuera del catálogo")

    aplicables = 0
    for clave, ficha in catalogo.items():
        if not isinstance(ficha, dict) or type(ficha.get("aplicable")) is not bool:
            pendientes.append(f"{clave}: falta indicar si es aplicable")
            continue
        resultado = resultados.get(clave)
        if not ficha["aplicable"]:
            if not _texto(ficha.get("motivo")):
                pendientes.append(f"{clave}: exclusión sin motivo")
            if clave in resultados and (
                not isinstance(resultado, dict) or resultado.get("estado") != "no_aplica"
            ):
                pendientes.append(f"{clave}: resultado incompatible con la exclusión")
            continue

        aplicables += 1
        if not isinstance(resultado, dict):
            pendientes.append(f"{clave}: falta resultado")
            continue
        estado = resultado.get("estado")
        if estado != "pasa":
            if estado not in ("falla", "bloqueado", "no_aplica"):
                estado = "estado inválido"
            pendientes.append(f"{clave}: {estado}")
        if not _texto(resultado.get("evidencia")):
            pendientes.append(f"{clave}: falta evidencia")
            continue
        if estado in ("pasa", "falla") and "puntuacion" in resultado:
            puntos = resultado["puntuacion"]
            if (isinstance(puntos, dict) and _texto(puntos.get("evidencia_antes"))
                    and _nota(puntos.get("antes")) and _nota(puntos.get("despues"))):
                puntuaciones[clave] = {"antes": puntos["antes"], "despues": puntos["despues"]}
            else:
                pendientes.append(f"{clave}: puntuación incompleta o inválida")

    if not aplicables:
        pendientes.append("No hay pruebas aplicables")
    return {"apto": not pendientes, "pendientes": pendientes, "puntuaciones": puntuaciones}
