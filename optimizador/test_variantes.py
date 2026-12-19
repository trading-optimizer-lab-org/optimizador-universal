import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .variantes import generar
else:
    from variantes import generar


class Variantes(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)

    def escribir(self, nombre, datos):
        ruta = self.raiz / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)
        return ruta

    def test_suma(self):
        datos = (b"def calcular(n):\n    total = 0\n    for i in range(n):\n"
                 b"        total += i\n    return total\n")
        ruta = self.escribir("src/calculo.py", datos)
        cambio, = generar(self.raiz)
        self.assertEqual(cambio["archivo"], "src/calculo.py")
        self.assertEqual(cambio["antes"], datos)
        self.assertEqual(ruta.read_bytes(), datos)
        self.assertEqual(cambio["despues"], b"def calcular(n):\n    return sum(range(n))\n")
        for codigo in (datos, cambio["despues"]):
            contexto = {}
            exec(codigo, contexto)
            for n in (-5, 0, 1, 200):
                self.assertEqual(contexto["calcular"](n), sum(range(n)))

    def test_independientes(self):
        linea = "for año in list(range(10)): pass\r\n".encode()
        self.escribir("modelo.py", linea * 2)
        a, b = generar(self.raiz)
        nueva = linea.replace(b"list(range(10))", b"range(10)")
        self.assertEqual(a["despues"], nueva + linea)
        self.assertEqual(b["despues"], linea + nueva)

    def test_exclusiones(self):
        for ruta in ("tests/a.py", "test_a.py", "a_test.py", "benchmarks/a.py",
                     "mediciones/a.py", "config.py", ".venv/a.py", "node_modules/a.py"):
            self.escribir(ruta, b"for i in list(range(10)): pass\n")
        self.escribir("error.py", b"def :")
        self.escribir("texto.js", b"const t = \x60\nreturn 'abc'.indexOf('a') >= 0;\n\x60;")
        self.assertEqual(list(generar(self.raiz)), [])

    def test_node(self):
        datos = b"function f() {\n  return 'abc'.indexOf('b') !== -1;\n}\nconsole.log(f());"
        self.escribir("lib.cjs", datos)
        cambio, = generar(self.raiz)
        self.assertIn(b"return 'abc'.includes('b');", cambio["despues"])
        if shutil.which("node"):
            for codigo in (datos, cambio["despues"]):
                self.assertEqual(subprocess.check_output(
                    ["node", "-e", codigo.decode()]).strip(), b"true")

    def test_unicos(self):
        for expr in (b"Array.from(new Set(xs))", b"[...new Set(xs)]"):
            datos = (b"function f(xs) {\n  return " + expr +
                     b".length;\n}\nconsole.log(f([1,1,2]),f([]));")
            self.escribir("datos.js", datos)
            cambio, = generar(self.raiz)
            self.assertIn(b"return new Set(xs).size;", cambio["despues"])
            if shutil.which("node"):
                for codigo in (datos, cambio["despues"]):
                    self.assertEqual(subprocess.check_output(
                        ["node", "-e", codigo.decode()]).strip(), b"2 0")


if __name__ == "__main__":
    unittest.main()
