import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import recursos
else:
    import recursos


NORMAL = dict(cpu_pct=15, ram_pct=40, disco_pct=10, libre_gb=20)


class RecursosTest(unittest.TestCase):
    def test_medicion_real(self):
        muestra = recursos.medir()
        for clave in ("cpu_pct", "ram_pct", "disco_pct"):
            self.assertTrue(0 <= muestra[clave] <= 100, muestra)
        self.assertGreaterEqual(muestra["libre_gb"], 0)

    def test_saturacion(self):
        self.assertFalse(recursos.saturado(NORMAL))
        for clave, valor in dict(cpu_pct=85, ram_pct=90, disco_pct=90, libre_gb=1).items():
            with self.subTest(clave=clave):
                self.assertTrue(recursos.saturado(dict(NORMAL, **{clave: valor})))

    def test_espera_y_liberacion(self):
        alta = dict(NORMAL, cpu_pct=95)
        with tempfile.TemporaryDirectory() as carpeta:
            with patch.object(recursos, "medir", return_value=alta):
                with self.assertRaisesRegex(TimeoutError, "saturado"):
                    with recursos.turno(Path(carpeta), 0):
                        self.fail()
            with patch.object(recursos, "medir", side_effect=[alta, NORMAL]):
                with recursos.turno(Path(carpeta), 3) as muestra:
                    self.assertEqual(muestra, NORMAL)

    @patch.object(recursos, "medir", return_value=NORMAL)
    def test_exclusion_y_muerte(self, medir):
        codigo = """
import sys, time, recursos
from pathlib import Path
recursos.medir = lambda: dict(cpu_pct=0, ram_pct=0, libre_gb=10)
with recursos.turno(Path(sys.argv[1]), 0):
    print('listo', flush=True)
    time.sleep(10)
"""
        with tempfile.TemporaryDirectory() as carpeta:
            with subprocess.Popen([sys.executable, "-B", "-c", codigo, carpeta],
                                  cwd=Path(__file__).parent, stdout=subprocess.PIPE,
                                  text=True) as hijo:
                try:
                    self.assertEqual(hijo.stdout.readline().strip(), "listo")
                    with self.assertRaisesRegex(TimeoutError, "en curso"):
                        with recursos.turno(Path(carpeta), 0.05):
                            self.fail()
                    medir.assert_not_called()
                finally:
                    hijo.kill()
            with recursos.turno(Path(carpeta), 0) as muestra:
                self.assertEqual(muestra, NORMAL)


if __name__ == "__main__":
    unittest.main()
