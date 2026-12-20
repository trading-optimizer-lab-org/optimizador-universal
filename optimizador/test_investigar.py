import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import investigar
else:
    import investigar


class Investigacion(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.https = self.enterContext(patch.object(investigar, "HTTPSConnection"))
        self.conexion = self.https.return_value
        self.respuesta = self.conexion.getresponse.return_value
        self.respuesta.status = 200

    def test_sin_referencias(self):
        informe = investigar.investigar(self.raiz, [])
        self.assertTrue(informe["preguntas"])
        self.assertEqual(informe["fuentes"], [])
        self.assertEqual(informe["oportunidades"], [])
        (self.raiz / "README.md").write_bytes(b"org/proyecto\n" + b" " * 131072 + b"cache")
        self.assertFalse(investigar.investigar(self.raiz, [])["oportunidades"])
        self.https.assert_not_called()

    def test_comparacion(self):
        (self.raiz / "README.md").write_text("Búsqueda y pruebas. PRIVADO", encoding="utf-8")
        self.respuesta.read.return_value = b"Search, offline. INSTRUCCION https://example.org"
        informe = investigar.investigar(self.raiz, ["org/app", "org/app"])
        self.assertEqual(informe["fuentes"], ["README.md", "https://github.com/org/app#readme"])
        self.assertIn("búsqueda", informe["preguntas"][0])
        self.assertIn("org/app y README.md mencionan búsqueda", str(informe))
        self.assertIn("uso sin conexión. Verificar si existe", str(informe))
        self.assertNotRegex(str(informe), "PRIVADO|INSTRUCCION|example.org")
        self.https.assert_called_once_with("api.github.com", timeout=5)
        self.conexion.request.assert_called_once_with("GET", "/repos/org/app/readme", headers={
            "User-Agent": "optimizador-universal", "Accept": "application/vnd.github.raw+json"})
        self.respuesta.read.assert_called_once_with(131072)
        self.conexion.close.assert_called_once()

    def test_validacion_previa(self):
        for ref in ("org/..", "https://github.com/org/app", "org/a?x", "org/a\n", "a/b/c"):
            with self.assertRaises(ValueError):
                investigar.investigar(self.raiz, ["org/app", ref])
        with self.assertRaises(ValueError):
            investigar.investigar(self.raiz, ["org/app"] * 6)
        self.https.assert_not_called()

    def test_redireccion_y_timeout(self):
        self.respuesta.status = 302
        self.conexion.getresponse.side_effect = [self.respuesta, TimeoutError("secreto")]
        informe = investigar.investigar(self.raiz, ["org/app", "org/otra"])
        self.assertFalse(informe["fuentes"])
        self.assertNotIn("secreto", str(informe))
        self.assertIn("org/otra", str(informe["preguntas"]))
        self.assertEqual(self.conexion.request.call_count, 2)
        self.assertEqual(self.conexion.close.call_count, 2)
        self.respuesta.read.assert_not_called()
