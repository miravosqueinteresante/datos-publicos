"""Contraste N3 de la generación anual publicada de Yacyretá.

Los valores del fixture (``verification/fixtures/yacyreta_anuales.json``) son
los totales anuales documentados en ``research_yacyreta_complete/findings.md``
y en las fuentes de EBY/ABC citadas allí: este chequeo es un contraste de
regresión, no una re-extracción. Cada registro publicado de
``generacion_total`` se compara con el total documentado de su año usando una
tolerancia relativa de 0.005. ``contexto`` se acepta por compatibilidad con la
interfaz común de los recálculos, pero no se necesita.
"""

import json
from pathlib import Path

from verification.model import ResultadoRecompute

CHECK = "N3-contraste-yacyreta"
TOLERANCIA_RELATIVA = 0.005
FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "yacyreta_anuales.json"


def _cargar_fixture() -> dict[int, float]:
    """Lee los totales anuales documentados (GWh) indexados por año."""
    with open(FIXTURE, encoding="utf-8") as archivo:
        return {int(anio): valor for anio, valor in json.load(archivo).items()}


def _anio(registro: dict) -> int | None:
    """Año de un registro a partir de ``fecha_inicio``, o None si no se puede."""
    fecha = registro.get("fecha_inicio")
    if not isinstance(fecha, str) or len(fecha) < 4 or not fecha[:4].isdigit():
        return None
    return int(fecha[:4])


def _es_numero(valor) -> bool:
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _coincide(publicado, esperado: float) -> bool:
    """Compara con tolerancia relativa; un esperado 0 exige igualdad exacta."""
    if not _es_numero(publicado):
        return False
    if esperado == 0:
        return publicado == esperado
    return abs(publicado - esperado) <= TOLERANCIA_RELATIVA * abs(esperado)


def verificar_yacyreta(
    records: list[dict], contexto: dict | None = None
) -> ResultadoRecompute:
    """Contrasta los registros de ``generacion_total`` contra los anuales documentados.

    Solo se consideran registros cuyo indicador es ``generacion_total`` y cuyo
    año figura en el fixture. Cada uno suma su id a ``cubiertos`` si coincide o
    a ``discrepancias`` (con ``id``, ``publicado`` y ``esperado``) si se aleja
    más de la tolerancia relativa. Si ningún registro es contrastable, el
    recálculo queda ``no_ejecutado`` para que el manifiesto no informe un falso
    ``ok``.
    """
    anuales = _cargar_fixture()
    cubiertos = set()
    discrepancias = []
    hubo_registros = False
    for registro in records:
        if registro.get("indicador") != "generacion_total":
            continue
        anio = _anio(registro)
        if anio is None or anio not in anuales:
            continue
        hubo_registros = True
        esperado = anuales[anio]
        publicado = registro.get("valor")
        if _coincide(publicado, esperado):
            cubiertos.add(registro.get("id"))
        else:
            discrepancias.append(
                {"id": registro.get("id"), "publicado": publicado, "esperado": esperado}
            )
    if not hubo_registros:
        return ResultadoRecompute(
            CHECK,
            set(),
            [],
            no_ejecutado="sin registros de generacion_total con año documentado",
        )
    return ResultadoRecompute(CHECK, cubiertos, discrepancias)
