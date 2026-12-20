import unittest

if __package__:
    from .veredicto import evaluar
else:
    from veredicto import evaluar


class Veredicto(unittest.TestCase):
    def setUp(self):
        self.ficha = dict(nombre="Carga", prueba="Abrir", metrica="ms",
                          prioridad="P1", aplicable=True, motivo="")
        self.catalogo = {"carga": self.ficha,
                         "red": dict(self.ficha, aplicable=False, motivo="Sin conexión")}
        self.resultado = dict(estado="pasa", evidencia="Carga en 20 ms")
        self.informe = dict(resultados={"carga": self.resultado}, hallazgos=[], mejoras=[])

    def evaluar(self):
        return evaluar(self.catalogo, self.informe)

    def test_sin_notas_inventadas(self):
        self.assertEqual(self.evaluar(), dict(apto=True, pendientes=[], puntuaciones={}))
        self.informe["resultados"]["red"] = dict(estado="no_aplica")
        self.assertTrue(self.evaluar()["apto"])

    def test_exclusiones(self):
        self.assertFalse(evaluar({}, self.informe)["apto"])
        self.assertFalse(evaluar({"red": self.catalogo["red"]},
                                 dict(self.informe, resultados={}))["apto"])
        self.informe["resultados"]["red"] = self.resultado
        self.assertFalse(self.evaluar()["apto"])
        del self.informe["resultados"]["red"]
        self.catalogo["red"]["motivo"] = " "
        self.assertFalse(self.evaluar()["apto"])

    def test_todas_las_pruebas_cuentan(self):
        self.catalogo["otra"] = dict(self.ficha, prioridad="P3")
        self.assertIn("otra: falta resultado", self.evaluar()["pendientes"])
        for estado in ("falla", "bloqueado", "no_aplica", "otro", None, []):
            with self.subTest(estado=estado):
                self.informe["resultados"]["otra"] = dict(self.resultado, estado=estado)
                self.assertFalse(self.evaluar()["apto"])

    def test_informe_invalido(self):
        for campo in self.informe:
            for valor in (None, "texto", [None], [{}]):
                with self.subTest(campo=campo, valor=valor):
                    informe = dict(self.informe, **{campo: valor})
                    self.assertFalse(evaluar(self.catalogo, informe)["apto"])
        self.informe["resultados"]["desconocido"] = self.resultado
        self.assertFalse(self.evaluar()["apto"])

    def test_resoluciones(self):
        for campo in ("hallazgos", "mejoras"):
            item = dict(material=True, estado="pendiente")
            self.informe[campo] = [item]
            self.assertFalse(self.evaluar()["apto"])
            item["estado"] = "resuelto"
            self.assertFalse(self.evaluar()["apto"])
            item["evidencia"] = "Repetición correcta"
            self.assertTrue(self.evaluar()["apto"])
        self.informe["mejoras"] = [dict(material="false")]
        self.assertFalse(self.evaluar()["apto"])
        self.informe["mejoras"] = [dict(material=False, descripcion="Ajustar color")]
        self.assertTrue(self.evaluar()["apto"])

    def test_notas_documentadas(self):
        puntos = dict(antes=0, despues=100, evidencia_antes="Carga en 120 ms")
        self.resultado["puntuacion"] = puntos
        self.assertEqual(self.evaluar()["puntuaciones"], {"carga": dict(antes=0, despues=100)})
        for valor in (False, None, "1", float("nan"), float("inf"), -1, 101):
            with self.subTest(valor=valor):
                puntos["antes"] = valor
                self.assertFalse(self.evaluar()["apto"])
                self.assertEqual(self.evaluar()["puntuaciones"], {})
        puntos.update(antes=30.5, evidencia_antes=" ")
        self.assertFalse(self.evaluar()["apto"])
        puntos["evidencia_antes"] = "Carga en 90 ms"
        self.resultado["evidencia"] = " "
        self.assertFalse(self.evaluar()["apto"])
        self.assertEqual(self.evaluar()["puntuaciones"], {})
