import json, os, tempfile, unittest
from verification.derivados import verificar_derivado
from verification.pipeline import VerificacionError

class TestDerivados(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = self.tmp.name
        self.origen = os.path.join(d, "origen.json")
        self.out = os.path.join(d, "derivado.json")
        json.dump([{"id": "a", "valor": 1.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}],
                  open(self.origen, "w"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_subconjunto_valido(self):
        json.dump([{"id": "a", "valor": 1.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}], open(self.out, "w"))
        m = verificar_derivado("derivado", self.out, "origen", manifiesto_dir=self.tmp.name,
                               origen_path=self.origen)
        self.assertEqual(m["resumen"]["registros"], 1)

    def test_valor_distinto_falla(self):
        json.dump([{"id": "a", "valor": 2.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}], open(self.out, "w"))
        with self.assertRaises(VerificacionError):
            verificar_derivado("derivado", self.out, "origen", manifiesto_dir=self.tmp.name,
                               origen_path=self.origen)
