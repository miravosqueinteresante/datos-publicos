"""Tests del bloque de arbolado (Task 1.3).

Verifican el artefacto publicado `www/datos/arbolado.json` contra los totales
conocidos y las invariantes que la página necesita. Si el JSON no existe, el
test falla: es la señal de que hay que correr el pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ARBOLADO = REPO / "www" / "datos" / "arbolado.json"
RECLAMOS = REPO / "www" / "datos" / "reclamos.json"

CATEGORIAS_SERVICIO = [
    "PODA DE ARBOLES EN LA VIA PUBLICA",
    "DESTRONQUE DE ARBOLES",
]
TITULAR = "PODA DE ARBOLES EN LA VIA PUBLICA"
FECHA_CORTE = "2026-09-11"


def load(path: Path):
    assert path.exists(), f"falta {path.name}: correr scripts/consolidar_reclamos.py"
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def data():
    return load(ARBOLADO)


@pytest.fixture(scope="module")
def reclamos():
    return load(RECLAMOS)


def all_categories(data):
    return [c for g in data["grupos"] for c in g["categorias"]]


def test_suma_grupo_servicio(data):
    servicio = next(g for g in data["grupos"] if g["grupo"] == "servicio")
    totales = {c["categoria"]: c["total"] for c in servicio["categorias"]}
    assert totales["PODA DE ARBOLES EN LA VIA PUBLICA"] == 1306
    assert totales["DESTRONQUE DE ARBOLES"] == 676
    assert servicio["total"] == 1306 + 676 == 1982


def test_poda_es_categoria_top(data, reclamos):
    assert data["titular"]["categoria"] == TITULAR
    assert data["titular"]["total"] == 1306
    top = reclamos["por_categoria"][0]
    assert top["nombre"] == TITULAR
    assert top["total"] == 1306


def test_anual_suma_total(data):
    for cat in all_categories(data):
        assert sum(cat["por_anio"].values()) == cat["total"], cat["categoria"]


def test_grupos_suman_total(data):
    assert sum(g["total"] for g in data["grupos"]) == data["total_registros_arbolado"]
    assert data["total_registros_arbolado"] == 3776


def test_administraciones_suman_total(data):
    for cat in all_categories(data):
        assert sum(cat["por_administracion"].values()) == cat["total"], cat["categoria"]


def test_ningun_registro_despues_del_corte(data):
    # Toda fecha cae en Rodríguez o Bello; ninguna en la gestión Núñez.
    ids = {a["id"] for a in data["administraciones"]}
    assert "nunez" not in " ".join(ids).lower()
    for cat in all_categories(data):
        assert set(cat["por_administracion"]).issubset(ids | {"sin_fecha"})
    assert data["_meta"]["fecha_corte"] == "11/09/2026"


def test_meta_declara_el_limite(data):
    assert "3/11/2026" in data["_meta"]["nota"]
    assert "no incluye" in data["_meta"]["nota"].lower()
