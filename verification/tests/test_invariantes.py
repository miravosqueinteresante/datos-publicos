import unittest
from verification.invariantes import invariantes

def r(indicador, valor, año=2025, unidad="GWh"):
    return {"id": f"x-{indicador}-{año}", "indicador": indicador, "valor": valor,
            "unidad": unidad, "fecha_inicio": f"{año}-01-01", "fecha_fin": f"{año}-12-31"}

class TestInvariantes(unittest.TestCase):
    def test_ande_perdidas_ok(self):
        rs = [r("perdidas_distribucion", 20.03, unidad="%"),
              r("perdidas_transmision", 4.37, unidad="%"),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertEqual(invariantes("ande", rs), [])

    def test_ande_perdidas_falla_marca_los_tres(self):
        rs = [r("perdidas_distribucion", 10.0, unidad="%"),
              r("perdidas_transmision", 4.37, unidad="%"),
              r("perdidas_totales", 24.40, unidad="%")]
        ids = {h.record_id for h in invariantes("ande", rs) if h.resultado == "falla"}
        self.assertEqual(ids, {"x-perdidas_distribucion-2025", "x-perdidas_transmision-2025", "x-perdidas_totales-2025"})

    def test_ande_consumo_consistente_con_perdidas(self):
        rs = [r("consumo_total", 29418.538),
              r("consumo_categoria_residencial", 7425.632545),
              r("consumo_categoria_electrointensivas", 5464.852192),
              r("consumo_categoria_otros", 6842.117693),
              r("consumo_categoria_industrial", 266.595986),
              r("consumo_categoria_gubernamental", 442.721865),
              r("consumo_categoria_muy_alta_tension", 253.382351),
              r("consumo_categoria_alta_tension", 886.324372),
              r("consumo_categoria_diferencial", 101.215024),
              r("consumo_categoria_alumbrado_publico", 236.466394),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertEqual(invariantes("ande", rs), [])

    def test_ande_consumo_inconsistente(self):
        rs = [r("consumo_total", 29418.538), r("consumo_categoria_residencial", 10000.0),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertTrue(any(h.resultado == "falla" for h in invariantes("ande", rs)))

    def test_itaipu_sectores_y_suministros(self):
        rs = [r("generacion_total", 100.0), r("generacion_sector_50hz", 40.0),
              r("generacion_sector_60hz", 60.0), r("suministro_paraguay", 30.0),
              r("suministro_brasil", 70.0)]
        self.assertEqual(invariantes("itaipu", rs), [])

    def test_itaipu_detecta_total_incoherente(self):
        rs = [r("generacion_total", 100.0), r("generacion_sector_50hz", 40.0),
              r("generacion_sector_60hz", 50.0)]
        self.assertTrue(any(h.resultado == "falla" for h in invariantes("itaipu", rs)))

    def test_yacyreta_ar_py_total(self):
        rs = [r("generacion_total", 100.0), r("suministro_argentina", 80.0),
              r("suministro_paraguay", 20.0)]
        self.assertEqual(invariantes("yacyreta", rs), [])

    def test_grupo_incompleto_no_falla(self):
        self.assertEqual(invariantes("itaipu", [r("generacion_total", 100.0)]), [])
