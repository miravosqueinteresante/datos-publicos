import json, unittest
from verification.recompute.ande import verificar_ande

ANDE = json.load(open("www/datos/ande-indicadores.json", encoding="utf-8"))

class TestAnde(unittest.TestCase):
    def test_repo_cubre_valores_oficiales(self):
        r = verificar_ande(ANDE)
        self.assertEqual(r.discrepancias, [])
        self.assertTrue({"ande-consumo_total-2025-01-01", "ande-clientes_total-2025-01-01"} <= r.cubiertos)

    def test_detecta_valor_alterado(self):
        copia = [dict(x) for x in ANDE]
        next(x for x in copia if x["indicador"] == "consumo_total")["valor"] = 30000.0
        r = verificar_ande(copia)
        self.assertEqual(len(r.discrepancias), 1)
        self.assertEqual(r.discrepancias[0]["id"], "ande-consumo_total-2025-01-01")
