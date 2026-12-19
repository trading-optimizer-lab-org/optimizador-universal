import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import acciones
else:
    import acciones


class AccionesTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.historial = Path(temporal.name) / "acciones.jsonl"
        self.config = dict(repo="trading-optimizer-lab-org/demo", workflow="ci.yml",
                           ref="main", portable=True, local_s=20, remoto_s=30,
                           cola_local_s=0, dato_privado="secreto")
        self.ejecutar = self.enterContext(patch.object(acciones.remoto, "ejecutar"))
        self.ejecutar.return_value = dict(ok=True, url="url", sha="a"*40, conclusion="success")
        self.medir = self.enterContext(patch.object(acciones.recursos, "medir"))
        self.medir.return_value = dict(cpu_pct=20, ram_pct=40, libre_gb=10)

    def test_sin_portabilidad(self):
        for portable in (False, "true", None):
            config = dict(self.config, portable=portable, remoto_s=1)
            self.assertIsNone(acciones.validar(config, self.historial)["ok"])
        self.ejecutar.assert_not_called()
        self.medir.assert_not_called()

    def test_cola_aprendizaje_y_aislamiento(self):
        self.config["cola_local_s"] = 15
        with patch.object(acciones.time, "monotonic", side_effect=[10, 55]):
            resultado = acciones.validar(self.config, self.historial)
        self.ejecutar.assert_called_once_with(self.config["repo"], "ci.yml", "main")
        self.assertEqual(resultado["sha"], "a"*40)
        self.assertNotIn("secreto", self.historial.read_text())
        local = acciones.validar(self.config, self.historial)
        self.assertEqual((local["ruta"], local["remoto_s"]), ("local", 45))
        otra = acciones.decidir(dict(self.config, ref="otra"), self.historial)
        self.assertEqual((otra["ruta"], otra["muestras"]), ("remoto", 0))
        self.ejecutar.assert_called_once()

    def test_saturacion_y_fallo_sin_aprendizaje(self):
        self.medir.return_value["cpu_pct"] = 99
        self.ejecutar.return_value = dict(ok=False, conclusion="failure")
        resultado = acciones.validar(self.config, self.historial)
        self.assertFalse(resultado["ok"])
        self.ejecutar.assert_called_once()
        self.assertFalse(self.historial.exists())

    def test_configuracion_invalida(self):
        for cambio in (dict(repo="otro/demo"), dict(local_s=-1), dict(remoto_s=float("nan"))):
            with self.assertRaises(ValueError):
                acciones.validar(dict(self.config, **cambio), self.historial)
        self.ejecutar.assert_not_called()
