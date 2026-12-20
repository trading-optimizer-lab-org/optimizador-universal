import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import validar_total as vt


class ValidarTotal(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.almacen = self.raiz / "almacen"
        self.turno = self.enterContext(patch.object(vt.recursos, "turno"))
        self.remoto = self.enterContext(patch.object(vt.acciones.remoto, "ejecutar"))
        self.config = dict(portable=True, repo="trading-optimizer-lab-org/demo",
                           workflow="ci.yml", ref="main", local_s=2, remoto_s=1)

    def verificar(self, **perfil):
        return vt.verificar(self.raiz, self.almacen, perfil)

    def test_detecta_y_reserva_turno(self):
        (self.raiz / "go.mod").touch()
        with patch.object(vt.auto, "comando", return_value=(b"", 3)) as comando:
            res = self.verificar(timeout=20, espera=5)
        self.assertTrue(res["ok"])
        self.turno.assert_called_once_with(self.almacen, timeout=5)
        comando.assert_called_once_with(["go", "test", "./..."], self.raiz, 20)
        self.assertEqual(res["evidencia"]["locales"][0]["duracion_ms"], 3)

    def test_sin_pruebas_o_solo_lint(self):
        self.assertFalse(self.verificar()["ok"])
        (self.raiz / "package.json").write_text(json.dumps({"scripts": {"lint": "lint"}}))
        with patch.object(vt.auto, "comando", return_value=(b"", 2)) as comando:
            self.assertFalse(self.verificar()["ok"])
            self.assertFalse(self.verificar(pruebas=[])["ok"])
            comando.assert_called_once()

    def test_fallo_conserva_diagnostico_y_continua(self):
        (self.raiz / "go.mod").touch()
        pruebas = [["{python}", "-c", "raise SystemExit('diagnostico')"],
                   ["{python}", "-c", "pass"]]
        self.remoto.return_value = dict(ok=True, sha="a" * 40)
        res = self.verificar(pruebas=pruebas, publicas=[self.config, dict(self.config)])
        self.assertFalse(res["ok"])
        fallo, exito = res["evidencia"]["locales"]
        self.assertIn("diagnostico", fallo["error"])
        self.assertTrue(exito["ok"])
        self.remoto.assert_called_once_with(self.config["repo"], "ci.yml", "main")
        a, b = res["evidencia"]["publicas"]
        self.assertEqual(a, b)

    def test_ruta_local_y_fallo_remoto(self):
        pruebas = [["{python}", "-V"]]
        res = self.verificar(pruebas=pruebas, publicas=[dict(portable=False)])
        self.assertTrue(res["ok"])
        self.assertIsNone(res["evidencia"]["publicas"][0]["ok"])
        self.remoto.assert_not_called()
        self.remoto.return_value = dict(ok=False, error="falló CI")
        self.assertFalse(self.verificar(pruebas=pruebas, publicas=[self.config])["ok"])

    def test_saturacion(self):
        self.turno.side_effect = TimeoutError("Equipo saturado")
        res = self.verificar(pruebas=[["{python}", "-V"]])
        self.assertFalse(res["ok"])
        self.assertEqual(res["evidencia"]["error"], "Equipo saturado")
