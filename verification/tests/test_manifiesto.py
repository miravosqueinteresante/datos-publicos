import json, os, tempfile, unittest
from verification.datasets import DatasetSpec
from verification.manifiesto import (construir_manifiesto, escribir_manifiesto,
                                     leer_manifiesto, sha256_json, verificar_offline)

SPEC = DatasetSpec("prueba", "datos.json", "registros")

def datos(valor=1.0):
    return [{"id": "p-1", "indicador": "x", "valor": valor, "unidad": "GWh",
             "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31",
             "estado_verificacion": "extraido"}]

class TestManifiesto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.data = os.path.join(self.dir, "datos.json")
        self.base = os.path.join(self.dir, "verificacion")
        os.makedirs(self.base)
        with open(self.data, "w", encoding="utf-8") as f:
            json.dump(datos(), f)

    def tearDown(self):
        self.tmp.cleanup()

    def _manifest(self):
        m = construir_manifiesto(SPEC, self.data, datos(), [], [], [])
        escribir_manifiesto(os.path.join(self.base, "prueba.json"), m)
        return m

    def test_roundtrip(self):
        m = self._manifest()
        self.assertEqual(leer_manifiesto(os.path.join(self.base, "prueba.json"))["dataset"], m["dataset"])

    def test_offline_ok(self):
        self._manifest()
        self.assertEqual([h for h in verificar_offline(SPEC, self.data, self.base) if h.resultado == "falla"], [])

    def test_offline_detecta_json_modificado(self):
        self._manifest()
        with open(self.data, "w", encoding="utf-8") as f:
            json.dump(datos(valor=99.0), f)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertTrue(any(h.resultado == "falla" and "hash" in h.detalle for h in hs))

    def test_offline_ignora_indentacion_y_fin_de_linea(self):
        self._manifest()
        with open(self.data, "w", encoding="utf-8", newline="\r\n") as f:
            json.dump(datos(), f, indent=4, sort_keys=True)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertEqual([h for h in hs if h.resultado == "falla"], [])

    def test_offline_detecta_cambio_de_contenido(self):
        self._manifest()
        with open(self.data, "w", encoding="utf-8") as f:
            json.dump(datos(valor=99.0), f, indent=4)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertTrue(any(h.resultado == "falla" and "hash" in h.detalle for h in hs))

    def test_sha256_json_no_depende_del_orden_de_claves(self):
        self.assertEqual(sha256_json({"a": 1, "b": 2}), sha256_json({"b": 2, "a": 1}))

    def test_offline_manifiesto_ausente_es_no_ejecutado(self):
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertEqual([h.resultado for h in hs], ["no_ejecutado"])

    def test_offline_detecta_resumen_inconsistente(self):
        m = self._manifest()
        m["resumen"]["estados"] = {"verificado": 1}
        escribir_manifiesto(os.path.join(self.base, "prueba.json"), m)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertTrue(any("estado" in h.detalle for h in hs))
