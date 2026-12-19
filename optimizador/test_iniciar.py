import io
import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import iniciar


class Entrada(TestCase):
    def test_solo_plan(self):
        with tempfile.TemporaryDirectory() as nombre:
            ruta = Path(nombre)
            (ruta / "Cargo.toml").touch()
            with patch.object(sys, "argv", ["iniciar", nombre]), patch("sys.stdout", new=io.StringIO()) as out:
                self.assertEqual(iniciar.main(), 0)
                self.assertEqual(json.loads(out.getvalue())[0]["tipo"], "rust")
                self.assertEqual(len(list(ruta.iterdir())), 1)

    def test_sin_duplicar(self):
        with tempfile.TemporaryDirectory() as nombre:
            argv = ["iniciar", nombre, nombre, "--ejecutar", "--almacen", nombre]
            with patch.object(sys, "argv", argv), patch("iniciar.calibrar"), patch(
                    "iniciar.ejecutar", return_value=[dict(campana={"estado":"sin_propuestas"})]
                    ) as lanzar, patch("sys.stdout", new=io.StringIO()):
                self.assertEqual(iniciar.main(), 1)
                self.assertEqual(len(lanzar.call_args.args[0]), 1)
