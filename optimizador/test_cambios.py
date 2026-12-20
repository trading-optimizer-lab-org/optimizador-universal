from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

import cambios


class Cambios(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name) / "proyecto"
        self.raiz.mkdir()
        self.fuente = self.raiz / "función nueva.py"
        self.fuente.write_bytes(b"abc")

    def test_sin_git(self):
        inicial = cambios.version(self.raiz)
        self.assertRegex(inicial, "^[0-9a-f]{64}$")
        self.fuente.touch()
        for nombre in ("memoria", ".paseo-probador", ".optimizador", "__pycache__", "dist"):
            carpeta = self.raiz / nombre
            carpeta.mkdir()
            (carpeta / "nuevo").write_bytes(b"x")
        self.assertEqual(inicial, cambios.version(self.raiz))
        self.fuente.write_bytes(b"xyz")
        editada = cambios.version(self.raiz)
        self.assertNotEqual(editada, inicial)
        self.fuente.rename(self.raiz / "otra.py")
        self.assertNotEqual(editada, cambios.version(self.raiz))

    def test_git(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.raiz, check=True)

        git("init", "-q")
        (self.raiz / ".gitignore").write_bytes(b"*.local\n")
        git("add", ".")
        inicial = cambios.version(self.raiz)
        (self.raiz / "solo.local").write_bytes(b"a")
        (self.raiz / "memoria").mkdir()
        (self.raiz / "memoria" / "estado.md").touch()
        self.assertEqual(inicial, cambios.version(self.raiz))
        self.fuente.write_bytes(b"xyz")
        editada = cambios.version(self.raiz)
        self.assertNotEqual(editada, inicial)
        nueva = self.raiz / "otra.py"
        nueva.touch()
        ampliada = cambios.version(self.raiz)
        self.assertNotEqual(ampliada, editada)
        git("add", ".")
        self.assertEqual(ampliada, cambios.version(self.raiz))
        nueva.unlink()
        self.assertEqual(editada, cambios.version(self.raiz))

    def test_enlace_externo(self):
        inicial = cambios.version(self.raiz)
        externa = self.raiz.parent / "externa"
        externa.mkdir()
        (externa / "dato").touch()
        try:
            (self.raiz / "enlace").symlink_to(externa, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual(inicial, cambios.version(self.raiz))

    def test_espera_estabilidad(self):
        serie = ["a", "b", "a", "c", FileNotFoundError(), "c", "d", "d"]
        with patch.object(cambios, "version", side_effect=serie), patch("time.sleep") as pausa:
            self.assertEqual(cambios.esperar_cambio(self.raiz, "a"), "d")
            self.assertEqual(pausa.call_args_list, [call(15)] * 7)

    def test_sin_ejecutable_git(self):
        (self.raiz / ".git").mkdir()
        with patch.object(subprocess, "check_output", side_effect=FileNotFoundError()):
            with self.assertRaisesRegex(RuntimeError, "Git"):
                cambios.esperar_cambio(self.raiz, "a")

    def test_intervalo_invalido(self):
        for valor in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                cambios.esperar_cambio(self.raiz, "a", valor)
