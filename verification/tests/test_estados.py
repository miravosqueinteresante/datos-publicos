import unittest

from verification.estados import asignar_estados
from verification.model import Hallazgo, ResultadoRecompute


def rec(i, estado="extraido", metodo="extraccion_pdf"):
    return {"id": i, "indicador": "x", "valor": 1.0, "metodo_extraccion": metodo,
            "estado_verificacion": estado}


class TestEstados(unittest.TestCase):
    def test_sin_hallazgos_queda_extraido(self):
        rs, motivos = asignar_estados([rec("a")], [], [])
        self.assertEqual(rs[0]["estado_verificacion"], "extraido")
        self.assertEqual(motivos, {})

    def test_curado_manual_queda_revisado(self):
        rs, _ = asignar_estados([rec("a", metodo="extraccion_manual")], [], [])
        self.assertEqual(rs[0]["estado_verificacion"], "revisado")

    def test_n3_cubierto_queda_verificado(self):
        rs, _ = asignar_estados([rec("a")], [], [ResultadoRecompute("N3-x", {"a"}, [])])
        self.assertEqual(rs[0]["estado_verificacion"], "verificado")

    def test_falla_n1_requiere_revision_con_motivo(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "a")
        rs, motivos = asignar_estados([rec("a")], [h], [])
        self.assertEqual(rs[0]["estado_verificacion"], "requiere_revision")
        self.assertEqual(motivos["a"], ["falta url"])

    def test_discrepancia_n3_en_conflicto(self):
        r = ResultadoRecompute("N3-x", {"a"}, [{"id": "a", "publicado": 1.0, "esperado": 2.0}])
        rs, motivos = asignar_estados([rec("a")], [], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "en_conflicto")
        self.assertIn("2.0", motivos["a"][0])

    def test_no_ejecutado_no_asciende(self):
        r = ResultadoRecompute("N3-x", set(), [], no_ejecutado="fuente caída")
        rs, _ = asignar_estados([rec("a")], [], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "extraido")

    def test_falla_gana_a_discrepancia(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "a")
        r = ResultadoRecompute("N3-x", {"a"}, [{"id": "a", "publicado": 1.0, "esperado": 2.0}])
        rs, _ = asignar_estados([rec("a")], [h], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "requiere_revision")

    def test_no_muta_la_entrada(self):
        original = rec("a")
        rs, _ = asignar_estados([original], [], [])
        self.assertEqual(original["estado_verificacion"], "extraido")
        self.assertIsNot(rs[0], original)
