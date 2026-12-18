import unittest
from verification.checks import chequeos_estructurales

def reg(**kw):
    base = {"id": "ande-consumo_total-2025-01-01", "entidad": "ANDE", "entidad_id": "ande",
            "indicador": "consumo_total", "valor": 29418.538, "unidad": "GWh",
            "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31", "fuente": "ANDE",
            "url": "https://www.ande.gov.py/x.pdf", "fecha_extraccion": "2026-12-18",
            "metodo_extraccion": "extraccion_pdf", "estado_verificacion": "extraido"}
    base.update(kw)
    return base

class TestEstructura(unittest.TestCase):
    def test_registro_valido_sin_hallazgos(self):
        self.assertEqual(chequeos_estructurales([reg()]), [])

    def test_campo_faltante(self):
        r = reg(); del r["url"]
        hs = chequeos_estructurales([r])
        self.assertEqual([h.resultado for h in hs], ["falla"])
        self.assertEqual(hs[0].record_id, "ande-consumo_total-2025-01-01")
        self.assertIn("url", hs[0].detalle)

    def test_id_duplicado(self):
        hs = chequeos_estructurales([reg(), reg(valor=1.0)])
        self.assertTrue(any(h.resultado == "falla" and "duplicado" in h.detalle for h in hs))

    def test_unidad_desconocida(self):
        hs = chequeos_estructurales([reg(unidad="TW")])
        self.assertTrue(any("unidad" in h.detalle for h in hs))

    def test_periodo_invalido(self):
        hs = chequeos_estructurales([reg(fecha_inicio="2025-12-31", fecha_fin="2025-01-01")])
        self.assertTrue(any("período" in h.detalle for h in hs))

    def test_periodos_superpuestos_mismo_indicador(self):
        hs = chequeos_estructurales([reg(), reg(id="otro-id", fecha_inicio="2025-06-01", fecha_fin="2026-05-31")])
        self.assertTrue(any("superpuesto" in h.detalle for h in hs))

    def test_valor_no_numerico(self):
        hs = chequeos_estructurales([reg(valor="29418,5")])
        self.assertTrue(any("valor" in h.detalle for h in hs))

    def test_estado_desconocido(self):
        hs = chequeos_estructurales([reg(estado_verificacion="ok")])
        self.assertTrue(any("estado" in h.detalle for h in hs))
