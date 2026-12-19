import json
import unittest

if __package__:
    from .medir import comparar
else:
    from medir import comparar


REGLAS = {
    "ms": dict(direccion="min", tolerancia=2, objetivo=True, minimo=5),
    "puntos": dict(direccion="max", tolerancia=1, objetivo=False, minimo=0),
}


class Comparacion(unittest.TestCase):
    def evaluar(self, tiempos, puntos=None):
        base = [dict(ms=100, puntos=100) for _ in tiempos]
        candidato = [dict(ms=t, puntos=p) for t, p in
                     zip(tiempos, puntos or [100] * len(tiempos))]
        return comparar(base, candidato, REGLAS)

    def test_umbral_y_tolerancia_inclusivos(self):
        resultado = self.evaluar([95, 95, 102], [99, 99, 99])
        self.assertEqual(resultado["estado"], "aceptado")
        self.assertEqual(resultado["mejora"], 5)
        json.dumps(resultado, allow_nan=False)

    def test_parejas_con_distinta_base(self):
        reglas = {"n": dict(direccion="max", tolerancia=0, objetivo=True, minimo=3)}
        resultado = comparar([dict(n=x) for x in [100, 10, 1000]],
                             [dict(n=x) for x in [110, 12, 1000]], reglas)
        self.assertEqual(resultado["mejora"], 10)
        self.assertEqual(resultado["estado"], "aceptado")

    def test_umbral_decimal(self):
        resultado = comparar([dict(ms=1, puntos=1)], [dict(ms=0.95, puntos=0.99)], REGLAS)
        self.assertEqual(resultado["estado"], "aceptado")

    def test_regresion_secundaria_tiene_prioridad(self):
        self.assertEqual(self.evaluar([80]*3, [98, 97, 110])["estado"], "rechazado")
        self.assertEqual(self.evaluar([80]*3, [98, 99, 110])["estado"], "inconcluso")

    def test_ruido_empate_y_mejora_insuficiente(self):
        for tiempos in ([90, 90, 120], [90, 100], [96, 96, 90]):
            self.assertEqual(self.evaluar(tiempos)["estado"], "inconcluso")

    def test_ceros(self):
        self.assertEqual(self.evaluar([0]*3)["mejora"], 100)
        cero = [dict(ms=0, puntos=100)]
        self.assertEqual(comparar(cero, cero, REGLAS)["mejora"], 0)
        with self.assertRaises(ValueError):
            comparar(cero, [dict(ms=1, puntos=100)], REGLAS)

    def test_invalidos(self):
        for valor in (float("nan"), float("inf"), None, -1, True, "2"):
            with self.assertRaises(ValueError):
                self.evaluar([90, 90, valor])
        for a, b in (([], []), ([{}], []), ([{}], [{}])):
            with self.assertRaises(ValueError):
                comparar(a, b, REGLAS)


if __name__ == "__main__":
    unittest.main()
