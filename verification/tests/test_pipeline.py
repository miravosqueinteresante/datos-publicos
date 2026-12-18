import json, os, tempfile, unittest
from verification.datasets import DatasetSpec
from verification.model import Hallazgo, ResultadoRecompute
from verification.pipeline import VerificacionError, verificar_y_publicar

SPEC = DatasetSpec("prueba", "datos.json", "registros")
REC = {"id": "p-1", "entidad": "ANDE", "indicador": "x", "valor": 1.0, "unidad": "GWh",
       "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31", "fuente": "ANDE",
       "url": "https://x/y", "fecha_extraccion": "2026-12-18",
       "metodo_extraccion": "extraccion_pdf", "estado_verificacion": "extraido"}

def _escribir(path, texto):
    with open(path, "w", encoding="utf-8") as f:
        f.write(texto)

def _leer(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.out = os.path.join(self.dir, "datos.json")
        self.md = os.path.join(self.dir, "verificacion")
        self.conocidos = os.path.join(self.dir, "conocidos.json")
        _escribir(self.conocidos, json.dumps({"excepciones": []}))
        _escribir(self.out, '[{"id": "previo"}]')

    def tearDown(self):
        self.tmp.cleanup()

    def test_publica_cuando_todo_pasa(self):
        m = verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 manifiesto_dir=self.md, conocidos_path=self.conocidos)
        self.assertEqual(_leer(self.out)[0]["id"], "p-1")
        self.assertEqual(m["resumen"]["registros"], 1)

    def test_no_publica_si_falla_invariante(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "p-1")
        with self.assertRaises(VerificacionError):
            verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 hallazgos_extra=[h], manifiesto_dir=self.md,
                                 conocidos_path=self.conocidos)
        self.assertEqual(_leer(self.out)[0]["id"], "previo")

    def test_no_publica_si_n3_discrepa(self):
        r = ResultadoRecompute("N3-x", {"p-1"}, [{"id": "p-1", "publicado": 1.0, "esperado": 2.0}])
        with self.assertRaises(VerificacionError):
            verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC, recomputes=[r],
                                 manifiesto_dir=self.md, conocidos_path=self.conocidos)
        self.assertEqual(_leer(self.out)[0]["id"], "previo")

    def test_conocido_degrada_a_aviso(self):
        h = Hallazgo("N2-x", "N2", "falla", "brecha documentada", "p-1")
        _escribir(self.conocidos, json.dumps({"excepciones": [
            {"dataset": "prueba", "check": "N2-x", "motivo": "brecha", "fecha": "2026-12-18"}]}))
        m = verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 hallazgos_extra=[h], manifiesto_dir=self.md,
                                 conocidos_path=self.conocidos)
        self.assertEqual(m["resumen"]["estados"], {"requiere_revision": 1})
