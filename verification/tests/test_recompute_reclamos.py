import os, tempfile, unittest
from openpyxl import Workbook
from verification.recompute.reclamos import recontar, verificar_reclamos

FILES = ["1790948115_1_AO2023.xlsx", "1790948115_2_AO2024.xlsx",
         "1790948115_3_AO2025.xlsx", "1790948115_4_AO2026.xlsx"]

def escribir(d, nombre, pendientes, finalizados):
    wb = Workbook()
    for hoja, filas in (("PENDIENTES", pendientes), ("FINALIZADOS", finalizados)):
        ws = wb.create_sheet(hoja)
        ws.append(["Nro Reclamo", "Tipo de reclamo", "Dependencia", "Estado", "Barrio"])
        for i, estado in enumerate(filas, start=1):
            ws.append([i, "PODA", "AMBIENTAL", estado, "CENTRO"])
    wb.save(os.path.join(d, nombre))

class TestReclamos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = self.tmp.name
        escribir(d, FILES[0], ["PENDIENTE"] * 2, ["FINALIZADO"])
        for f in FILES[1:]:
            escribir(d, f, [], [])
        self.pub = {"kpis": {"total": 3, "pendientes": 2, "finalizados": 1, "tasa_resolucion": 33.3}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_recuento_coincide(self):
        r = verificar_reclamos(self.pub, {"local_sources": self.tmp.name})
        self.assertEqual(r.discrepancias, [])

    def test_detecta_total_distinto(self):
        self.pub["kpis"]["total"] = 4
        self.assertEqual(verificar_reclamos(self.pub, {"local_sources": self.tmp.name}).discrepancias[0]["campo"], "total")

    def test_sin_fuente_no_ejecutado(self):
        self.assertIsNotNone(verificar_reclamos(self.pub, {}).no_ejecutado)

    def test_falta_un_xlsx_no_ejecutado(self):
        os.remove(os.path.join(self.tmp.name, FILES[0]))
        self.assertIsNotNone(verificar_reclamos(self.pub, {"local_sources": self.tmp.name}).no_ejecutado)

    def test_estado_anulado_en_hoja_pendiente_no_es_pendiente(self):
        escribir(self.tmp.name, FILES[2], ["PENDIENTE", "ANULADO"], ["FINALIZADO"])
        self.pub["kpis"] = {"total": 6, "pendientes": 3, "finalizados": 2, "tasa_resolucion": 33.3}
        r = verificar_reclamos(self.pub, {"local_sources": self.tmp.name})
        self.assertEqual(r.discrepancias, [])

    def test_nro_vacio_se_cuenta_y_se_informa(self):
        wb = Workbook()
        ws = wb.create_sheet("PENDIENTES")
        ws.append(["Nro Reclamo", "Tipo de reclamo", "Dependencia", "Estado", "Barrio"])
        ws.append(["   ", "PODA", "AMBIENTAL", "PENDIENTE", "CENTRO"])
        wb.save(os.path.join(self.tmp.name, FILES[1]))
        detalle = recontar(self.tmp.name)
        self.assertEqual(detalle["filas_sin_nro"], 1)
        self.assertEqual(detalle["total"], 4)
        self.assertEqual(detalle["pendientes"], 3)
        self.pub["kpis"] = {"total": 4, "pendientes": 3, "finalizados": 1, "tasa_resolucion": 25.0}
        self.assertEqual(verificar_reclamos(self.pub, {"local_sources": self.tmp.name}).discrepancias, [])
