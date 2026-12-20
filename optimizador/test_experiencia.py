import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .experiencia import exportar, recomendar, registrar
else:
    from experiencia import exportar, recomendar, registrar


class TestExperiencia(unittest.TestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.datos = self.raiz / "local"

    def test_orden_rol_y_permisos(self):
        self.assertEqual(recomendar(self.datos, "a", ["y", "x"]), "y")
        self.assertFalse(self.datos.exists())
        registrar(self.datos, "b", "x", True, 1)
        registrar(self.datos, "a", "z", True, 1)
        self.assertEqual(recomendar(self.datos, "a", ["y", "x"]), "y")
        registrar(self.datos, "a", "y", False, 1)
        self.assertEqual(recomendar(self.datos, "a", ["y", "x"]), "x")
        with self.assertRaises(ValueError):
            recomendar(self.datos, "a", [])

    def test_calidad_tiempo_y_tokens(self):
        opciones = ["fallo", "lento", "parcial", "caro", "barato"]
        registrar(self.datos, "r", "fallo", False, 0, 0)
        registrar(self.datos, "r", "lento", True, 9, 0)
        registrar(self.datos, "r", "parcial", True, 2)
        registrar(self.datos, "r", "caro", True, 2, 100)
        registrar(self.datos, "r", "barato", True, 2, 50)
        self.assertEqual(recomendar(self.datos, "r", opciones), "barato")
        registrar(self.datos, "r", "barato", False, 0, 0)
        self.assertEqual(recomendar(self.datos, "r", opciones), "caro")

    def test_exportacion_explicita_y_concurrente(self):
        def guardar(i):
            registrar(self.datos, "r", "m", i % 2 == 0, 1, None if i % 2 else 5)

        with ThreadPoolExecutor(4) as grupo:
            list(grupo.map(guardar, range(10)))
        self.assertFalse((self.raiz / "memoria").exists())
        nota = exportar(self.datos, self.raiz)
        self.assertEqual(nota.parent, self.raiz.resolve() / "memoria" / "notas")
        texto = nota.read_text(encoding="utf-8")
        self.assertEqual(texto.count("| r | m | 5/10 | 10.000 | 25 | 5 |"), 1)
        self.assertNotIn(str(self.raiz), texto)
        self.assertNotEqual(exportar(self.datos, self.raiz), nota)

    def test_rechaza_datos_invalidos(self):
        for args in [("r\nx", "m", True, 1), ("r", "m", 1, 0),
                     ("r", "m", True, float("nan")), ("r", "m", True, -1),
                     ("r", "m", True, 0, -1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                registrar(self.datos, *args)
        self.assertFalse(self.datos.exists())
