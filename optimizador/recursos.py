"""Coordinación local de mediciones pesadas entre procesos cooperantes."""

import ctypes
import errno
import math
import os
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path


def _windows():
    class Memoria(ctypes.Structure):
        _fields_ = [("longitud", ctypes.c_uint32), ("uso", ctypes.c_uint32),
                    ("datos", ctypes.c_uint64 * 7)]

    class Valor(ctypes.Structure):
        _fields_ = [("estado", ctypes.c_uint32), ("numero", ctypes.c_double)]

    memoria = Memoria()
    memoria.longitud = ctypes.sizeof(memoria)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memoria)):
        raise ctypes.WinError()

    pdh = ctypes.windll.pdh
    consulta = ctypes.c_void_p()
    if pdh.PdhOpenQueryW(None, 0, ctypes.byref(consulta)):
        raise OSError("No se pudo abrir la consulta de rendimiento de Windows")
    try:
        contadores = []
        for ruta in (r"\Processor(_Total)\% Processor Time",
                     r"\PhysicalDisk(_Total)\% Idle Time"):
            contador = ctypes.c_void_p()
            if pdh.PdhAddEnglishCounterW(consulta, ruta, 0, ctypes.byref(contador)):
                raise OSError(f"Contador de Windows no disponible: {ruta}")
            contadores.append(contador)
        if pdh.PdhCollectQueryData(consulta):
            raise OSError("Falló la primera lectura de rendimiento")
        time.sleep(0.25)
        if pdh.PdhCollectQueryData(consulta):
            raise OSError("Falló la segunda lectura de rendimiento")
        valores = []
        for contador in contadores:
            valor = Valor()
            # PDH_FMT_DOUBLE. Los estados 0 y 1 indican datos válidos.
            if (pdh.PdhGetFormattedCounterValue(contador, 0x200, None, ctypes.byref(valor))
                    or valor.estado not in (0, 1)):
                raise OSError("Windows devolvió un contador de rendimiento inválido")
            valores.append(valor.numero)
        return valores[0], memoria.uso, 100 - valores[1]
    finally:
        pdh.PdhCloseQuery(consulta)


def _linux():
    def leer():
        with open("/proc/stat", encoding="ascii") as archivo:
            cpu = list(map(int, archivo.readline().split()[1:9]))
        with open("/proc/diskstats", encoding="ascii") as archivo:
            discos = {fila[2]: int(fila[12]) for linea in archivo
                      if len(fila := linea.split()) >= 14 and not fila[2].startswith("loop")}
        return sum(cpu), cpu[3] + cpu[4], discos, time.monotonic()

    total, espera, discos, inicio = leer()
    time.sleep(0.25)
    final, inactivo, actuales, fin = leer()
    cpu = 100 * (1 - (inactivo - espera) / max(1, final - total))
    ocupado = max((actuales[d] - discos[d] for d in discos.keys() & actuales.keys()), default=0)
    with open("/proc/meminfo", encoding="ascii") as archivo:
        memoria = {k: int(v) for k, v, *_ in map(str.split, archivo)}
    ram = 100 * (1 - memoria["MemAvailable:"] / memoria["MemTotal:"])
    return cpu, ram, ocupado / (10 * (fin - inicio))


def medir() -> dict:
    """Mide CPU, RAM, actividad de disco y espacio libre en GiB del volumen de trabajo."""
    if os.name == "nt":
        cpu, ram, disco = _windows()
    elif sys.platform.startswith("linux"):
        cpu, ram, disco = _linux()
    else:
        raise NotImplementedError("Las mediciones requieren Windows o Linux")
    return {
        "cpu_pct": min(100, max(0, cpu)),
        "ram_pct": min(100, max(0, ram)),
        "disco_pct": min(100, max(0, disco)),
        "libre_gb": shutil.disk_usage(".").free / 2**30,
    }


def saturado(muestra: dict) -> bool:
    return (muestra["cpu_pct"] >= 85 or muestra["ram_pct"] >= 90
            or muestra.get("disco_pct", 0) >= 90 or muestra["libre_gb"] < 2)


def _reservar(archivo):
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            raise
        return False
    return True


@contextmanager
def turno(directorio: Path, timeout=120):
    """Todos los participantes deben usar el mismo directorio local."""
    if timeout < 0 or not math.isfinite(timeout):
        raise ValueError("El tiempo de espera debe ser finito y no negativo")
    limite = time.monotonic() + timeout
    directorio.mkdir(parents=True, exist_ok=True)
    # El sistema libera el bloqueo al cerrar o morir. Borrar el archivo permitiría
    # que dos procesos bloquearan archivos distintos bajo el mismo nombre.
    with (directorio / "medicion.lock").open("a+b") as archivo:
        reservado = False
        while True:
            reservado = reservado or _reservar(archivo)
            if reservado:
                muestra = medir()
                if not saturado(muestra):
                    yield muestra
                    return
            restante = limite - time.monotonic()
            if restante <= 0:
                raise TimeoutError("Equipo saturado" if reservado else "Medición en curso")
            time.sleep(min(restante, 0.5))
