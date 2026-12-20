import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .dimensiones import catalogo
else:
    from dimensiones import catalogo


class Dimensiones(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def crear(self, nombre, texto=""):
        archivo = self.raiz / nombre
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto, encoding="utf-8")

    def test_base(self):
        datos = catalogo(self.raiz)
        self.assertEqual(len(datos), 29)
        prioridades = []
        for clave, ficha in datos.items():
            self.assertRegex(clave, "^[a-z_]+$")
            self.assertIs(ficha["aplicable"], False)
            self.assertIs(type(ficha["prioridad"]), int)
            prioridades.append(ficha["prioridad"])
            for campo in ("nombre", "prueba", "metrica", "motivo"):
                self.assertTrue(ficha[campo].strip())
        self.assertEqual(prioridades, sorted(prioridades, reverse=True))

    def test_documentos(self):
        self.crear("guia.md")
        self.crear("node_modules/otro/index.html")
        self.crear(".venv/cli.py")
        datos = catalogo(self.raiz)
        self.assertTrue(datos["documentacion"]["aplicable"])
        self.assertFalse(datos["cpu"]["aplicable"])
        self.assertNotIn("web", datos)

    def test_python(self):
        self.crear("src/cli.py", "raise RuntimeError()")
        self.crear("pyproject.toml", '[project]\ndependencies=["FastAPI", "OpenAI>=1"]')
        self.crear("db/schema.sql")
        self.crear("Dockerfile")
        datos = catalogo(self.raiz)
        for clave in ("cli", "api", "ia", "tokens", "red", "sql", "contenedores", "cpu"):
            self.assertTrue(datos[clave]["aplicable"])
        self.assertFalse(datos["diseno"]["aplicable"])

    def test_web(self):
        self.crear("package.json", '{"dependencies":{"react":"1"},"private":"marca_privada"}')
        self.crear("otro/package.json", "{")
        datos = catalogo(self.raiz)
        self.assertIn("web", datos)
        self.assertTrue(datos["accesibilidad"]["aplicable"])
        self.assertNotIn("marca_privada", json.dumps(datos))
        self.assertEqual(datos, catalogo(self.raiz))
