import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import puerta


def guardar(ruta, datos):
    ruta.write_text(json.dumps(datos), encoding="utf-8")


class Puerta(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.home = Path(temporal.name).resolve()
        self.raiz = self.home / "producto"
        self.raiz.mkdir()
        self.fuente = self.raiz / "programa.py"
        self.fuente.write_bytes(b"print(1)")
        v = puerta.version(self.raiz)
        nombre = str(self.raiz)
        if os.name == "nt":
            nombre = nombre.lower()
        clave = hashlib.sha256(nombre.encode()).hexdigest()[:20]
        base = self.home / ".paseo-probador" / "campanas" / clave / "campana"
        flujos = ["mision", "hostil", "seguridad", "friccion", "integracion"]
        historial = []
        self.estado = dict(root=str(self.raiz), uid=base.name, dir=str(base), fase="APROBADO",
                           racha=2, activa=None, pendientes=[], n=2, historial=historial,
                           modo="total", version=v, flujos=flujos)
        for token, fase in (("uno", "CONFIRMAR"), ("dos", "APROBADO")):
            carpeta = base / token
            carpeta.mkdir(parents=True)
            datos = token.encode()
            (carpeta / "datos").write_bytes(datos)
            pruebas = [dict(flujo=f, dimension=f, estado="PASA", archivo="datos",
                            caso=f"caso {f} {token}", esperado="bien", observado="bien hecho")
                       for f in flujos]
            misiones = [f"explorar el producto {i} {token}" for i in range(3)]
            medicion = dict(tarea="consultar", llamadas=1, latenciaMs=2, tamanoBytes=5,
                            exitoPrimera=True, archivo="datos")
            comun = dict(token=token, version=v, agente="agente-" + token, veredicto="APTO",
                         desafio="nuevo desafío " + token)
            informe = dict(**comun, pruebas=pruebas, misionesExploradas=misiones,
                           hallazgos=[], limites=[], mejoras=[], repetidos=[], versionObservada=v,
                           entornoReal=dict(capa="cli-limpio", superficies=["consola local"],
                                            archivo="datos"), eficiencia=[medicion, medicion])
            huellas = [hashlib.sha256(datos).hexdigest()] * 8
            historial.append(dict(**comun, final=token == "dos", dir=str(carpeta), fecha=token,
                                  casos=[p["caso"] for p in pruebas], misiones=misiones,
                                  evidencia=huellas))
            guardar(carpeta / "informe.json", informe)
            guardar(carpeta / "recibo.json", dict(r=informe, fecha=token, fase=fase, evidence=huellas))
        self.base = base
        self.control = self.home / "control.mjs"

    def verificar(self):
        with patch.object(puerta, "_estado", return_value=self.estado):
            return puerta.comprobar(self.raiz, self.control)

    def test_vigencia(self):
        resultado = self.verificar()
        self.assertTrue(resultado["aprobado"], resultado)
        self.fuente.write_bytes(b"print(2)")
        self.assertFalse(self.verificar()["aprobado"])

    def test_solo_total_y_cerrada(self):
        for cambio in (dict(modo="normal"), dict(fase="CONFIRMAR"), dict(racha=1),
                       dict(pendientes=["error"]), dict(root=str(self.home))):
            with self.subTest(cambio=cambio), patch.dict(self.estado, cambio):
                self.assertFalse(self.verificar()["aprobado"])

    def test_independencia(self):
        self.estado["historial"][0]["agente"] = "agente-dos"
        self.assertIn("independiente", self.verificar()["motivo"])

    def test_ambas_rondas(self):
        for ronda in ("uno", "dos"):
            for nombre in ("datos", "informe.json", "recibo.json"):
                with self.subTest(ronda=ronda, nombre=nombre):
                    ruta = self.base / ronda / nombre
                    antes = ruta.read_bytes()
                    ruta.write_bytes(b"{}")
                    self.assertFalse(self.verificar()["aprobado"])
                    ruta.write_bytes(antes)

    @unittest.skipUnless(shutil.which("node"), "Node no instalado")
    def test_control_externo(self):
        guardar(self.base.parent / "estado.json", self.estado)
        kit = Path(__file__).resolve().parents[1] / "kit" / "control.mjs"
        if not kit.is_file():
            kit = self.control
            kit.write_text(
                "import fs from 'node:fs'; if(process.argv[2]!=='estado')process.exit(1);"
                f"console.log(fs.readFileSync({json.dumps(str(self.base.parent / 'estado.json'))},'utf8'));",
                encoding="utf-8")
        with patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)):
            resultado = puerta.comprobar(self.raiz, kit)
        self.assertTrue(resultado["aprobado"], resultado)

    def test_control_ausente(self):
        self.assertEqual(puerta.comprobar(self.raiz, self.control)["estado"], "ERROR")
