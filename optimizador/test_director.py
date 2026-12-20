import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import director as d


class Director(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.raiz = self.home / "ejemplo"
        self.raiz.mkdir()
        (self.raiz / "hola.py").write_text("print('hola')", encoding="utf-8")
        self.base = self.home / "datos"
        self.dir = d.carpeta(self.raiz, self.base)
        self.dir.mkdir(parents=True)
        self.plan = d.analizar(self.raiz)
        self.estado = dict(fase="NUEVA", perfil={"pruebas": [["{python}", "hola.py"]]})
        self.chat = self.enterContext(patch.object(d, "orca", autospec=True))
        self.chat.crear.return_value = "chat-1"
        self.chat.enviar.return_value = "id-1"

    def iniciar(self):
        d.encargar(self.raiz, self.dir, self.estado, self.plan, "Revisa el ejemplo")

    def test_sin_duplicar(self):
        self.chat.enviar.side_effect = RuntimeError("Sin confirmación")
        with self.assertRaises(RuntimeError):
            self.iniciar()
        self.estado = d.leer_json(self.dir / "estado.json")
        with self.assertRaises(ValueError):
            self.iniciar()
        self.chat.crear.assert_called_once()
        self.chat.enviar.assert_called_once()

    def test_turno_y_version(self):
        self.iniciar()
        self.chat.leer.return_value = dict(estado="done", texto="FIN-anterior")
        r = d.recoger(self.raiz, self.dir, self.estado)
        self.assertEqual(r["fase"], "EN_CURSO")
        self.chat.leer.return_value = dict(estado="done", texto="FIN-" + self.estado["turno"])
        d.recoger(self.raiz, self.dir, self.estado)
        (self.raiz / "otra.py").touch()
        with self.assertRaises(ValueError):
            d.verificar(self.raiz, self.base, self.dir, self.estado)

    def test_controles_no_son_aprobacion(self):
        self.iniciar()
        self.chat.leer.return_value = dict(estado="done", texto="FIN-" + self.estado["turno"])
        with patch("recursos.medir", return_value=dict(cpu_pct=0, ram_pct=0, libre_gb=20)):
            r = d.avanzar(self.raiz, self.base, self.dir, self.estado, d.CONTROL)
        self.chat.esperar.assert_called_once_with("id-1")
        self.assertEqual(r["fase"], "CONTROLADO", r)
        r = d.revisar(self.raiz, self.dir, self.estado, d.CONTROL)
        self.assertFalse(r["apto"])
        self.assertTrue(r["pendientes"])
        self.iniciar()
        self.chat.crear.assert_called_once()
        self.assertEqual(self.chat.enviar.call_count, 2)

    def test_sin_cierre_si_falla_recibo(self):
        self.iniciar()
        s = self.estado
        v = self.plan["version"]
        s.update(fase="EN_PRUEBA", version=v, token="abc", campana="id", ronda=2, segundos=1)
        out = self.dir / s["turno"]
        d.escribir(out / "controles.json", dict(ok=True, version=v, areas=self.plan["areas"]))
        d.escribir(out / "revision.json", dict(version=v, turno=s["turno"], hallazgos=[],
                    mejoras=[], resultados={k: dict(estado="pasa", evidencia="prueba")
                    for k, f in self.plan["areas"].items() if f["aplicable"]}))
        with patch("rondas.recibir", return_value=dict(campana="id", fase="APROBADO")) as recibir, \
                patch("puerta.comprobar", return_value=dict(aprobado=False)):
            r = d.recibir(self.raiz, self.dir, s, d.CONTROL, self.base)
        recibir.assert_called_once_with(self.raiz, d.CONTROL, v, campana="id", token="abc")
        self.assertEqual(r["fase"], "BLOQUEADO")
