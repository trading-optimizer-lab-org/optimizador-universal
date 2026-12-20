import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import indicadores
else:
    import indicadores


class Indicadores(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name).resolve()

    def crear(self, ruta, texto):
        archivo = self.raiz / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto, encoding="utf-8")

    def test_senales_por_proyecto(self):
        self.crear("app.py", "import openai\n" + "#\n" * 500)
        self.crear("pyproject.toml", '[project]\ndependencies=["openai"]')
        inicial = indicadores.analizar(self.raiz)
        self.assertEqual(inicial["mediciones"]["fuentes_mas_500_lineas"], 1)
        self.assertEqual(inicial["mediciones"]["dependencias_declaradas"], 1)
        self.assertIn("coste_por_peticion", inicial["propuestas"])
        self.assertNotIn("latencia_p95_ms", inicial["propuestas"])
        self.crear("bench/run.py", "")
        self.crear("tests/test_app.py", "")
        self.crear("README.md", "Uso")
        resultado = indicadores.analizar(self.raiz)
        self.assertIn("latencia_p95_ms", resultado["propuestas"])
        self.assertIn("tiempo_pruebas_ms", resultado["propuestas"])
        self.assertEqual(resultado["mediciones"]["archivos_prueba"], 1)
        self.assertEqual(resultado["mediciones"]["documentos"], 1)
        self.assertEqual(len(set(inicial["oportunidades"]) - set(resultado["oportunidades"])), 2)

    def test_solo_agregados(self):
        marca = self.raiz / "ejecutado"
        self.crear("privado.py", f"open({str(marca)!r}, 'w').close()")
        self.crear("node_modules/a/test.js", "")
        self.crear(".git/test.py", "")
        self.crear("package.json", json.dumps({
            "scripts": {"test": "echo Error: no test specified", "build:privado": "secreto"},
            "dependencies": {"privado": "secreto"}, "devDependencies": {"privado": "*"},
        }))
        resultado = indicadores.analizar(self.raiz)
        self.assertFalse(marca.exists())
        self.assertEqual(resultado["mediciones"]["archivos_fuente"], 1)
        self.assertEqual(resultado["mediciones"]["dependencias_declaradas"], 1)
        self.assertIn("tiempo_compilacion_ms", resultado["propuestas"])
        self.assertNotIn("fallos_pruebas", resultado["propuestas"])
        self.assertNotRegex(json.dumps(resultado), "privado|secreto")

    def test_limites_y_errores(self):
        self.crear("package.json", "[]")
        self.crear("grande.py", "x" * (indicadores._POR_ARCHIVO + 1))
        self.assertEqual(indicadores.analizar(self.raiz)["mediciones"]["lecturas_omitidas"], 2)
        with patch.object(indicadores, "_ENTRADAS", 1):
            self.assertEqual(indicadores.analizar(self.raiz)["mediciones"]["inventario_truncado"], 1)

    def test_enlaces(self):
        self.crear("fuera/app.py", "import openai")
        proyecto = self.raiz / "proyecto"
        proyecto.mkdir()
        try:
            (proyecto / "otro").symlink_to(self.raiz / "fuera", target_is_directory=True)
            (proyecto / "app.py").symlink_to(self.raiz / "fuera/app.py")
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual(indicadores.analizar(proyecto)["mediciones"]["archivos_fuente"], 0)
        with self.assertRaises(ValueError):
            indicadores.analizar(proyecto / "otro")
