import json, unittest
from verification.checks import chequeos_objeto

class TestObjetos(unittest.TestCase):
    def test_datasets_reales_sin_fallas(self):
        for n in ["reclamos", "arbolado", "emergencia", "grafo"]:
            obj = json.load(open(f"www/datos/{n}.json", encoding="utf-8"))
            fallas = [h for h in chequeos_objeto(n, obj) if h.resultado == "falla"]
            self.assertEqual(fallas, [], n)

    def test_reclamos_total_incoherente(self):
        obj = json.load(open("www/datos/reclamos.json", encoding="utf-8"))
        obj["kpis"]["total"] += 1
        self.assertTrue(any(h.resultado == "falla" for h in chequeos_objeto("reclamos", obj)))

    def test_arbolado_total_incoherente(self):
        obj = json.load(open("www/datos/arbolado.json", encoding="utf-8"))
        obj["total_registros_arbolado"] += 1
        self.assertTrue(any(h.resultado == "falla" for h in chequeos_objeto("arbolado", obj)))

    def test_grafo_relacion_huerfana(self):
        obj = json.load(open("www/datos/grafo.json", encoding="utf-8"))
        obj["relaciones"][0]["destino"] = "inexistente"
        self.assertTrue(any("inexistente" in h.detalle for h in chequeos_objeto("grafo", obj)))
