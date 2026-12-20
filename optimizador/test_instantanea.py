from pathlib import Path
import subprocess
import tempfile
import unittest

from auto import copiar
from cambios import version


class Instantanea(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.base = Path(temporal.name).resolve()
        self.raiz = self.base / "proyecto"
        self.raiz.mkdir()

    def escribir(self, ruta, dato=b"prueba"):
        archivo = self.raiz / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_bytes(dato)
        return archivo

    def git(self, *args):
        subprocess.run(["git", *args], check=True, cwd=self.raiz)

    def test_git_incluye_fuentes_nuevas_y_cambios_locales(self):
        self.git("init", "-q")
        self.escribir(".gitignore", b"*.local")
        self.escribir("codigo.py")
        borrado = self.escribir("borrado.py")
        self.git("add", ".")
        borrado.unlink()
        self.escribir("codigo.py", b"editado")
        self.escribir("datos.local")
        nueva = self.escribir("src/función nueva.py")
        copia = self.base / "copia"
        firma = copiar(self.raiz, copia)
        self.assertEqual((copia / "codigo.py").read_bytes(), b"editado")
        self.assertEqual((copia / "src/función nueva.py").read_bytes(), b"prueba")
        self.assertFalse((copia / "datos.local").exists())
        self.assertFalse((copia / "borrado.py").exists())
        self.assertEqual(version(self.raiz), version(copia))
        nueva.write_bytes(b"distinto")
        self.assertNotEqual(firma, copiar(self.raiz, self.base / "control"))

    def test_exclusiones_con_y_sin_git(self):
        self.escribir("src/app.py")
        for ruta in (".env", "src/.ENV.local", "src/.env/config", ".ssh/id_rsa",
                     ".aws/credentials", ".npmrc", "cert/key.pem", "credentials.json",
                     "memoria/estado.md", ".paseo-probador/salida", ".optimizador/datos",
                     "dist/salida", "node_modules/dep", "src/__pycache__/archivo.pyc", "a.log"):
            self.escribir(ruta)
        for con_git in (False, True):
            with self.subTest(git=con_git):
                if con_git:
                    self.git("init", "-q")
                    self.git("add", "-f", ".env", "src/app.py")
                copia = self.base / str(con_git)
                copiar(self.raiz, copia)
                self.assertEqual(list(copia.rglob("*")), [copia / "src", copia / "src/app.py"])
                self.assertEqual(version(self.raiz), version(copia))

    def test_enlace_a_archivo_externo(self):
        externo = self.base / "fuera"
        externo.write_bytes(b"prueba")
        try:
            (self.raiz / "enlace").symlink_to(externo)
        except OSError as error:
            self.skipTest(str(error))
        copia = self.base / "copia"
        copiar(self.raiz, copia)
        self.assertFalse(list(copia.iterdir()))
