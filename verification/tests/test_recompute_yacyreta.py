import unittest
from verification.recompute.yacyreta import verificar_yacyreta

def rec(año, valor):
    return {"id": f"yacyreta-generacion_total-{año}", "indicador": "generacion_total",
            "valor": valor, "fecha_inicio": f"{año}-01-01", "fecha_fin": f"{año}-12-31"}

class TestYacyreta(unittest.TestCase):
    def test_repo_coincide_con_fixture(self):
        import json
        d = json.load(open("www/datos/yacyreta-indicadores.json", encoding="utf-8"))
        r = verificar_yacyreta(d, {})
        self.assertEqual(r.discrepancias, [])
        self.assertIn("yacyreta-generacion_total-2019", r.cubiertos)

    def test_detecta_valor_alterado(self):
        r = verificar_yacyreta([rec(2019, 99.0)], {})
        self.assertEqual(r.discrepancias[0]["id"], "yacyreta-generacion_total-2019")

    def test_sin_registros_contrastables_no_ejecutado(self):
        r = verificar_yacyreta([rec(2015, 1.0)], {})
        self.assertIsNotNone(r.no_ejecutado)
        self.assertEqual(r.cubiertos, set())
