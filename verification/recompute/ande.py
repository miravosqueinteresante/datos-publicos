"""Contraste N3 de los indicadores publicados de ANDE contra valores oficiales.

Este chequeo es un contraste de regresión: los valores del fixture
(``verification/fixtures/ande_2025.json``) ya fueron validados manualmente
contra el BAGP 2025 / Pliego 21 y están documentados en
``docs/fuentes/ande-data-map.md``; no se vuelve a extraer el PDF. Se toma cada
registro publicado con ``fecha_inicio`` de 2025 cuyo indicador figura en el
fixture y se compara su ``valor`` con el oficial usando la tolerancia relativa
indicada (``tol_rel`` 0 exige igualdad exacta).
"""

import json
from pathlib import Path

from verification.model import ResultadoRecompute

CHECK = "N3-valores-oficiales-ande"
ANIO = "2025"
FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "ande_2025.json"


def _cargar_fixture():
    """Lee los valores oficiales de referencia."""
    with open(FIXTURE, encoding="utf-8") as archivo:
        return json.load(archivo)


def _es_numero(valor):
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _coincide(publicado, esperado, tol_rel):
    """Compara con tolerancia relativa; ``tol_rel`` 0 exige igualdad exacta."""
    if not _es_numero(publicado):
        return False
    if tol_rel == 0:
        return publicado == esperado
    return abs(publicado - esperado) <= tol_rel * abs(esperado)


def _del_anio(registro):
    """True si el registro corresponde al año del contraste."""
    fecha = registro.get("fecha_inicio")
    return isinstance(fecha, str) and fecha.startswith(ANIO)


def verificar_ande(records: list[dict], contexto: dict | None = None) -> ResultadoRecompute:
    """Contrasta los registros de ANDE de 2025 contra los valores oficiales.

    ``contexto`` se acepta por compatibilidad con la interfaz común de los
    recálculos, pero este contraste no lo necesita. Devuelve ``cubiertos`` con
    los ids que coinciden y ``discrepancias`` con ``id``, ``publicado`` y
    ``esperado`` por cada registro que no coincide. Si no hay registros de 2025
    de los indicadores del fixture, el recálculo no se ejecuta y se informa el
    motivo en ``no_ejecutado``.
    """
    oficiales = _cargar_fixture()
    cubiertos = set()
    discrepancias = []
    hubo_registros = False
    for registro in records:
        if not _del_anio(registro):
            continue
        referencia = oficiales.get(registro.get("indicador"))
        if referencia is None:
            continue
        hubo_registros = True
        publicado = registro.get("valor")
        esperado = referencia["valor"]
        if _coincide(publicado, esperado, referencia["tol_rel"]):
            cubiertos.add(registro.get("id"))
        else:
            discrepancias.append(
                {"id": registro.get("id"), "publicado": publicado, "esperado": esperado}
            )
    if not hubo_registros:
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado=f"sin registros con fecha_inicio de {ANIO}"
        )
    return ResultadoRecompute(CHECK, cubiertos, discrepancias)
