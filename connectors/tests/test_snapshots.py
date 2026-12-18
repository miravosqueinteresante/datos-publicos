"""Snapshots de los datos publicados: contrato estructural, no conteos exactos.

Los conectores crecen (un año nuevo en el CSV del ONS, una categoría nueva de
ANDE), así que los conteos exactos se cambian por propiedades estructurales y
por valores históricos fijos que un cambio legítimo no debería mover.
"""

import json
import pathlib
import unittest

from verification.checks import REQUERIDOS

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def _del_anio(records, indicador, anio):
    """Registro de ``indicador`` con ``fecha_inicio`` del año ``anio``."""
    return next(
        r
        for r in records
        if r["indicador"] == indicador and r["fecha_inicio"].startswith(anio)
    )


class TestSnapshots(unittest.TestCase):
    def test_ande_estructura(self):
        ande = _load("www/datos/ande-indicadores.json")
        self.assertGreaterEqual(len(ande), 75)
        for registro in ande:
            faltantes = [campo for campo in REQUERIDOS if campo not in registro]
            self.assertEqual(faltantes, [], registro.get("id"))

    def test_ande_valores_historicos(self):
        ande = _load("www/datos/ande-indicadores.json")
        fijos = {
            "consumo_total": 29418.538,
            "perdidas_distribucion": 20.03,
            "perdidas_totales": 24.4,
        }
        for indicador, esperado in fijos.items():
            registro = _del_anio(ande, indicador, "2025")
            self.assertAlmostEqual(registro["valor"], esperado, places=3, msg=indicador)
        self.assertAlmostEqual(
            _del_anio(ande, "factor_carga", "2025")["valor"], 63.6, places=1
        )
        self.assertEqual(_del_anio(ande, "clientes_total", "2025")["valor"], 1680946)

    def test_itaipu_estructura(self):
        itaipu = _load("www/datos/itaipu-indicadores.json")
        self.assertEqual(len(itaipu) % 5, 0)
        indicadores = {r["indicador"] for r in itaipu}
        self.assertEqual(len(indicadores), 5)
        por_anio = {}
        for registro in itaipu:
            por_anio.setdefault(registro["fecha_inicio"][:4], set()).add(
                registro["indicador"]
            )
        for anio, presentes in por_anio.items():
            self.assertEqual(presentes, indicadores, anio)

    def test_itaipu_2025(self):
        itaipu = _load("www/datos/itaipu-indicadores.json")
        valor = _del_anio(itaipu, "generacion_total", "2025")["valor"]
        self.assertAlmostEqual(valor, 72403, delta=72403 * 0.005)

    def test_yacyreta_estructura_y_historicos(self):
        yacyreta = _load("www/datos/yacyreta-indicadores.json")
        self.assertGreaterEqual(len(yacyreta), 14)
        for anio, esperado in (("2019", 17281), ("2020", 14857.292)):
            valor = _del_anio(yacyreta, "generacion_total", anio)["valor"]
            self.assertEqual(valor, esperado, anio)


if __name__ == "__main__":
    unittest.main()
