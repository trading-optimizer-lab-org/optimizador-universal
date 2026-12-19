import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ciclo


class Ciclo(unittest.TestCase):
    def test_comparte_espera(self):
        with tempfile.TemporaryDirectory() as nombre:
            t = dict(ruta=nombre, acciones=dict(repo="ejemplo"))
            with patch("ciclo.validar", return_value=dict(ok=True, ruta="remoto")) as validar:
                filas = ciclo.ejecutar([t, t], Path(nombre))
            validar.assert_called_once()
            self.assertEqual(len(filas), 2)
            self.assertTrue(all(f["acciones"]["ok"] for f in filas))

    def test_pendiente(self):
        with tempfile.TemporaryDirectory() as nombre:
            tarea = dict(ruta=nombre, acciones=dict(portable=False))
            self.assertIn("error", ciclo.ejecutar([tarea], Path(nombre))[0])

    def test_perfil(self):
        with tempfile.TemporaryDirectory() as nombre:
            raiz = Path(nombre)
            (raiz / "go.mod").touch()
            self.assertEqual(ciclo.perfil(raiz)["medir"], ["go", "test", "./..."])
