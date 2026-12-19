import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .aprender import Memoria
else:
    from aprender import Memoria


class TestMemoria(unittest.TestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = Path(temporal.name) / "compartida"
        self.memoria = Memoria(self.carpeta)

    def test_persistencia_y_privacidad(self):
        clave = "contenido privado del proyecto"
        self.assertIsNone(self.memoria.previo(clave))
        self.memoria.guardar(clave, "r", "inconcluso", -1, 0)
        otra = Memoria(self.carpeta)
        self.assertEqual(otra.previo(clave), "inconcluso")
        otra.guardar(clave, "r", "aceptado", 2, 1)
        self.assertEqual(self.memoria.previo(clave), "aceptado")
        self.assertNotIn(clave.encode(), otra.ruta.read_bytes())
        self.assertNotIn(clave, json.dumps(otra.resumen(), allow_nan=False))

    def test_recomendaciones(self):
        for regla, estado in (("x", "aceptado"), ("y", "rechazado"), ("z", "error")):
            self.memoria.guardar(regla, regla, estado, 1, 2)
        self.memoria.guardar("otra", "x", "inconcluso", -2, 1)
        self.assertGreater(self.memoria.prioridad("x"), self.memoria.prioridad("nueva"))
        self.assertLess(self.memoria.prioridad("y"), 0)
        resumen = self.memoria.resumen()
        self.assertEqual(resumen["recomendaciones"], ["x"])
        self.assertEqual(resumen["reglas"]["x"]["mejora_media"], 1)
        self.assertEqual(resumen["reglas"]["x"]["segundos"], 3)
        self.assertEqual(resumen["reglas"]["z"]["errores"], 1)

    def test_concurrencia(self):
        def escribir(i):
            Memoria(self.carpeta).guardar(str(i), "r", "aceptado", i, 1)

        with ThreadPoolExecutor(max_workers=4) as grupo:
            list(grupo.map(escribir, range(16)))
        self.assertEqual(self.memoria.resumen()["intentos"], 16)

    def test_datos_invalidos(self):
        for datos in (("otro", 0, 0), ("error", float("nan"), 1), ("aceptado", 1, -1)):
            with self.assertRaises(ValueError):
                self.memoria.guardar("c", "r", *datos)
        self.assertEqual(self.memoria.resumen()["intentos"], 0)


if __name__ == "__main__":
    unittest.main()
