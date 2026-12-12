"""Tests del artefacto de emergencia (espera y cierre por dependencia).

Fijan los valores verificados el 12/12/2026 contra los cuatro Excel del DAC.
Si el pipeline cambia, estos tests son los que detectan que una cifra
publicada dejó de ser cierta.
"""

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from scripts.build_emergencia import build  # noqa: E402

SRC = r"C:\Users\pc\Desktop\Proyectos\Reclamos Municipalidad"


@pytest.fixture(scope="module")
def data():
    return build(SRC)


def test_totales(data):
    assert data["_meta"]["fecha_corte"] == "11/09/2026"
    assert data["espera"]["global"]["n"] == 10503
    assert sum(data["espera"]["global"]["cubos"].values()) == 10503


def test_espera_servicio_por_estado_y_no_por_hoja(data):
    s = data["espera"]["servicio"]
    assert s["n"] == 1890          # no 1896: excluye anulados y prueba
    assert s["mediana"] == 750.0
    assert s["p90"] == 1260
    assert s["cubos"] == {"lt90": 124, "d90_364": 362, "d365_729": 437, "gte730": 967}


def test_cierre_ambiental_tiene_hueco_en_2024(data):
    ga = next(c for c in data["cierre"] if c["etiqueta"] == "Gestión Ambiental")
    assert ga["por_anio"]["2023"]["tasa"] == 2.1
    assert ga["por_anio"]["2024"]["cubierto"] is False
    assert ga["por_anio"]["2024"]["tasa"] is None
    assert ga["por_anio"]["2024"]["finalizados"] == 0
    assert ga["por_anio"]["2025"]["tasa"] == 11.6
    assert ga["por_anio"]["2026"]["tasa"] == 0.8


def test_cierre_vigilancia(data):
    pmv = next(c for c in data["cierre"] if c["etiqueta"] == "Policía Municipal de Vigilancia")
    assert [pmv["por_anio"][a]["tasa"] for a in ("2023", "2024", "2025", "2026")] == [
        95.6, 88.4, 57.0, 21.2,
    ]


def test_cobertura_cuatro_anios(data):
    assert data["cobertura_finalizados"]["2024"] == {"cubiertas": 5, "totales": 13}
    assert data["cobertura_finalizados"]["2023"] == {"cubiertas": 10, "totales": 14}
    assert set(data["cobertura_finalizados"]) == {"2023", "2024", "2025", "2026"}


def test_barrios_solo_2025_y_2026(data):
    assert data["barrios"]["2025"] == {"con_arbolado": 78, "total": 112}
    assert data["barrios"]["2026"] == {"con_arbolado": 61, "total": 69}
    assert set(data["barrios"]) == {"2025", "2026"}


def test_cinco_dependencias_ordenadas(data):
    assert len(data["cierre"]) == 5
    assert data["cierre"][0]["etiqueta"] == "Gestión Ambiental"
    assert data["cierre"][1]["etiqueta"] == "Policía Municipal de Vigilancia"


def test_artefacto_serializa(data, tmp_path):
    import json
    out = tmp_path / "emergencia.json"
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert json.loads(out.read_text(encoding="utf-8"))["espera"]["servicio"]["n"] == 1890
