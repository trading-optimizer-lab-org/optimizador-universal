import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import auto
import demo
import automejora


class Integracion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name) / "proyecto"
        self.datos = Path(tmp.name) / "datos"
        demo.preparar(self.raiz)
        bloqueo = patch("recursos.medir", return_value=dict(cpu_pct=10, ram_pct=10, libre_gb=8))
        bloqueo.start()
        self.addCleanup(bloqueo.stop)

    def test_campana(self):
        r = auto.campana(self.raiz, demo.PERFIL, self.datos)
        self.assertEqual(r["estado"], "aceptado", r)
        salida = Path(r["carpeta"])
        self.assertEqual(json.loads((salida / "informe.json").read_text())["fuente"], r["fuente"])
        subprocess.run(["git", "apply", "--check", str(salida / "mejora.patch")],
                       cwd=self.raiz, check=True)
        self.assertEqual((self.raiz / "calculo.py").read_text(), demo.FUENTE)
        self.assertEqual(auto.Memoria(self.datos).resumen()["intentos"], 1)

    def test_prefiltro_equivalente_y_revocable(self):
        from variantes import _python
        for datos in list(automejora.corpus()) + [b"x = 1", "x = 'día'".encode()]:
            self.assertEqual(list(_python(datos, True)), list(_python(datos, False)))
        m = auto.Memoria(self.datos)
        for estado in ("aceptado", "rechazado"):
            m.guardar(automejora.firma(), "prefiltro", estado, 0, 1)
            self.assertEqual(automejora.activo(m), estado == "aceptado")

    def test_verificacion_final_falla(self):
        cfg = dict(demo.PERFIL, final=[["{python}", "-c", "raise SystemExit(7)"]])
        r = auto.campana(self.raiz, cfg, self.datos)
        self.assertEqual(r["estado"], "error")
        self.assertFalse((Path(r["carpeta"]) / "mejora.patch").exists())
        self.assertEqual(auto.Memoria(self.datos).resumen()["recomendaciones"], [])

    def test_proteger(self):
        alias = self.raiz / ".." / self.raiz.name
        self.assertEqual(auto.seguro(alias, "calculo.py", demo.PERFIL),
                         self.raiz.resolve() / "calculo.py")
        self.assertFalse(auto.coincide("otro/src/a.py", "src/*.py"))
        self.assertTrue(auto.coincide("src/lib/a.py", "src/**/*.py"))
        self.assertTrue(auto.coincide("src/a.py", "src/**/*.py"))
        self.assertFalse(auto.coincide("lib/a.py", "a.py"))
        for nombre in ["test_a.py", "bench.py", "c.py", "conftest.py", "medir.py", "e2e/check.py"]:
            (self.raiz / nombre).parent.mkdir(exist_ok=True)
            (self.raiz / nombre).touch()
            with self.assertRaises(ValueError):
                auto.seguro(self.raiz, nombre, dict(editar=["*.py"], proteger=["c.py"]))
        with self.assertRaises(ValueError):
            auto.seguro(self.raiz, "../fuera.py", demo.PERFIL)

    def test_generador_externo(self):
        propuesta = [{"nombre": "formula", "archivo": "calculo.py",
                      "contenido": "def calcular(n):\n    return (n*(n-1)//2 if n>0 else 0)\n"}]
        cfg = dict(demo.PERFIL, generador=["{python}", "-c", f"print({json.dumps(propuesta)!r})"])
        r = auto.campana(self.raiz, cfg, self.datos)
        self.assertEqual(r["estado"], "aceptado", r)
        self.assertEqual(r["intentos"][0]["regla"], "formula")
