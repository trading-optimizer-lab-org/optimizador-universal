import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import rondas


CONTROL = Path(__file__).resolve().parents[1] / "kit" / "control.mjs"


class Rondas(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.raiz = self.home / "producto de prueba"
        self.raiz.mkdir()
        self.plan = dict(objetivo="Comprobar el cálculo", proposito="Calcular sumas fiables",
                         flujos=["suma"])
        self.args = (self.raiz, CONTROL)
        self.activa = dict(version="abc123", token="t", dir=str(self.home), agente="a",
                           final=True)
        self.estado = dict(self.plan, modo="total", fase="EN_PRUEBA", uid="c", n=2,
                           dir=str(self.home), activa=self.activa, latido=None,
                           racha=1, pendientes=[])

    def abrir(self):
        return rondas.abrir(*self.args, **self.plan, version="abc123")

    def test_iniciar_fuera_del_producto(self):
        def simular(raiz, control, orden, *args):
            if orden == "estado":
                return {"fase": "SIN_INICIAR"}
            if orden == "iniciar":
                ruta = Path(args[0])
                self.assertFalse(ruta.is_relative_to(self.raiz))
                self.assertEqual(json.loads(ruta.read_text("utf-8")), dict(self.plan, modo="total"))
                return {"fase": "EXPLORAR", "activa": None}
            self.assertEqual((orden, args), ("abrir", ("abc123",)))
            return self.estado

        with patch("rondas._kit", side_effect=simular):
            self.assertFalse(self.abrir()["reutilizada"])

    def test_recupera_sin_duplicar_ni_perder_flujos_descubiertos(self):
        self.estado["flujos"] = ["suma", "resta"]
        with patch("rondas._kit", return_value=self.estado) as kit:
            ronda = self.abrir()
            kit.assert_called_once_with(*self.args, "estado")
        self.assertTrue(ronda["reutilizada"])
        self.assertEqual(ronda["activa"]["agente"], "a")
        self.assertIn(ronda["informe"], ronda["encargo"])
        self.assertEqual(ronda["ronda"], 2)

    def test_no_modifica_campanas_incompatibles(self):
        for cambio in (dict(modo="normal"), dict(objetivo="Otro objetivo"), dict(flujos=[]),
                       dict(fase="PAUSA"), dict(fase="DETENIDO"),
                       dict(fase="APROBADO", version="abc123", activa=None),
                       dict(activa=dict(self.activa, version="distinta"))):
            with self.subTest(cambio=cambio), patch("rondas._kit", return_value=self.estado | cambio) as kit:
                with self.assertRaises(ValueError):
                    self.abrir()
                kit.assert_called_once_with(*self.args, "estado")

    def test_no_evalua_una_version_distinta(self):
        with patch("rondas._kit", return_value=self.estado) as kit:
            with self.assertRaisesRegex(ValueError, "versión"):
                rondas.recibir(*self.args, "distinta")
            kit.assert_called_once_with(*self.args, "estado")

    def test_no_muta_otra_campana_o_ronda(self):
        for funcion, dato in ((rondas.vincular, "id"), (rondas.recibir, "abc123")):
            for campana, token in (("otra", "t"), ("c", "otro"), (None, "t"), ("c", None)):
                with self.subTest(funcion=funcion, campana=campana, token=token), patch(
                        "rondas._kit", return_value=self.estado) as kit:
                    with self.assertRaisesRegex(ValueError, "campaña o el token"):
                        funcion(*self.args, dato, campana=campana, token=token)
                    kit.assert_called_once_with(*self.args, "estado")

    def test_error_del_control(self):
        archivo = self.home / "control.mjs"
        archivo.touch()
        fallo = subprocess.CompletedProcess([], 1, "", "Informe inválido")
        with patch("rondas.subprocess.run", return_value=fallo):
            with self.assertRaisesRegex(ValueError, "Informe inválido"):
                rondas.vincular(self.raiz, archivo, "id")

    @unittest.skipUnless(CONTROL.is_file() and shutil.which("node"), "Requiere el kit privado y Node")
    def test_kit_aislado(self):
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        estado = rondas._kit(*self.args, "estado")
        self.assertTrue(Path(estado["folder"]).resolve().is_relative_to(self.home))
        ronda = self.abrir()
        identidad = dict(campana=ronda["campana"], token=ronda["activa"]["token"])
        archivo = Path(estado["folder"]) / "estado.json"
        antes = archivo.read_bytes()
        with self.assertRaisesRegex(ValueError, "campaña o el token"):
            rondas._kit(*self.args, "asignar", "probador-1", "otra", identidad["token"])
        self.assertEqual(archivo.read_bytes(), antes)
        rondas.vincular(*self.args, "probador-1", **identidad)
        self.assertEqual(self.abrir()["activa"]["token"], ronda["activa"]["token"])
        ruta = Path(ronda["informe"])
        informe = json.loads(ruta.read_text("utf-8"))
        informe.update(agente="probador-1", versionObservada="abc123", veredicto="BLOQUEADO",
                       desafio="Probar sin red", limites=["Entorno inaccesible"])
        informe["pruebas"][0].update(estado="BLOQUEADO", observado="Sin acceso al entorno")
        ruta.write_text(json.dumps(informe), encoding="utf-8")
        antes = archivo.read_bytes()
        with self.assertRaisesRegex(ValueError, "campaña o el token"):
            rondas._kit(*self.args, "evaluar", "abc123", identidad["campana"], "otro")
        self.assertEqual(archivo.read_bytes(), antes)
        self.assertFalse((ruta.parent / "recibo.json").exists())
        resultado = rondas.recibir(*self.args, "abc123", **identidad)
        self.assertEqual(resultado["fase"], "BLOQUEADO")
        self.assertEqual(resultado["informe"], informe)
        self.assertTrue(Path(resultado["recibo"]).is_file())
        self.assertFalse(list(self.raiz.iterdir()))
