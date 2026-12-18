import unittest
from verification.recompute.itaipu import descargar_csv, recomputar, verificar_itaipu

CSV = open("verification/fixtures/itaipu_ons.csv", encoding="utf-8").read()

def rec(indicador, valor):
    return {"id": f"itaipu-{indicador}-2020", "indicador": indicador, "valor": valor,
            "fecha_inicio": "2020-01-01", "fecha_fin": "2020-12-31"}

RECORDS = [rec("generacion_total", 2.0), rec("generacion_sector_60hz", 1.2),
           rec("generacion_sector_50hz", 0.8), rec("suministro_brasil", 1.4),
           rec("suministro_paraguay", 0.6)]

class TestItaipu(unittest.TestCase):
    def test_recomputa_fixture(self):
        self.assertEqual(recomputar(CSV), {
            ("generacion_total", 2020): 2.0, ("generacion_sector_60hz", 2020): 1.2,
            ("generacion_sector_50hz", 2020): 0.8, ("suministro_brasil", 2020): 1.4,
            ("suministro_paraguay", 2020): 0.6})

    def test_todo_coincide(self):
        r = verificar_itaipu(RECORDS, {"ons_csv": CSV})
        self.assertEqual(r.discrepancias, [])
        self.assertEqual(len(r.cubiertos), 5)

    def test_detecta_valor_alterado(self):
        rs = [dict(x) for x in RECORDS]
        rs[0]["valor"] = 99.0
        r = verificar_itaipu(rs, {"ons_csv": CSV})
        self.assertEqual(r.discrepancias[0]["id"], "itaipu-generacion_total-2020")

    def test_csv_malformado_no_ejecutado(self):
        r = verificar_itaipu(RECORDS, {"ons_csv": "din_instante;val_itaipu_total\n2020-01-01;x\n"})
        self.assertIsNotNone(r.no_ejecutado)
        self.assertEqual(r.cubiertos, set())

    def test_sin_csv_no_ejecutado(self):
        self.assertIsNotNone(verificar_itaipu(RECORDS, {}).no_ejecutado)

    def test_descargar_csv_usa_el_fetcher_inyectado(self):
        self.assertEqual(
            descargar_csv(fetcher=lambda url: b"din_instante;val_itaipu_total\n"),
            "din_instante;val_itaipu_total\n",
        )

    def test_descargar_csv_propaga_el_error_de_red(self):
        def falla(url):
            raise OSError("sin red")
        with self.assertRaises(OSError):
            descargar_csv(fetcher=falla)
