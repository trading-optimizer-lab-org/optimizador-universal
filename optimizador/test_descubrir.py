import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .descubrir import descubrir
else:
    from descubrir import descubrir


class Descubrimiento(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.raiz = Path(carpeta.name)

    def crear(self, ruta, texto=""):
        archivo = self.raiz / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto, encoding="utf-8")

    def test_sin_proyecto(self):
        self.assertEqual(descubrir(self.raiz)["tipo"], "desconocido")
        with self.assertRaises(FileNotFoundError):
            descubrir(self.raiz / "ausente")

    def test_mixto(self):
        for ruta in ("Cargo.toml", "go.mod", "pyproject.toml", "pom.xml", "pnpm-lock.yaml"):
            self.crear(ruta)
        self.crear("package.json", '{"scripts":{"test":"vitest", "deploy":"publicar"}}')
        datos = descubrir(self.raiz)
        self.assertEqual(datos["tipo"], "node+python+rust+go+maven")
        self.assertEqual(datos["pruebas"], [["pnpm", "run", "test"],
                         ["python", "-m", "pytest", "-q"], ["cargo", "test"],
                         ["go", "test", "./..."], ["mvn", "test"]])

    def test_paquete_invalido(self):
        for contenido in ("{", "[]", '{"scripts":null}', '{"scripts":{"test":false}}'):
            self.crear("package.json", contenido)
            self.assertEqual(descubrir(self.raiz)["pruebas"], [])

    def test_perfiles_solo_lectura(self):
        self.crear("certeza.py", "raise RuntimeError")
        self.crear("herramientas/bucle_eval.py", "raise RuntimeError")
        self.crear("scripts/bench/bucle-eval.mjs")
        self.crear("package.json", '{"name":"browsen-workspace","scripts":{"test":"exit 1"}}')
        antes = list(self.raiz.rglob("*"))
        datos = descubrir(self.raiz)
        self.assertEqual(datos["tipo"], "browsen+certeza")
        self.assertEqual(datos["pruebas"], [["npm", "run", "test"],
                                           ["python", "-m", "pytest", "-q", "tests"]])
        self.assertIn("--perfil micro", json.dumps(datos))
        self.assertIn("--perfil rapido", json.dumps(datos))
        self.assertNotIn("--guardar-base", json.dumps(datos))
        self.assertCountEqual(antes, self.raiz.rglob("*"))

    def test_probador(self):
        self.crear("configurar.mjs")
        self.crear("pruebas/comprobar.mjs")
        datos = descubrir(self.raiz)
        self.assertEqual(datos["tipo"], "probador")
        self.assertEqual(datos["pruebas"], [["node", "pruebas/comprobar.mjs"]])
