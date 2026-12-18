"""Registro de los recálculos N3 disponibles, indexados por nombre de dataset.

Cada función recibe los registros publicados y un contexto opcional, y devuelve
un :class:`ResultadoRecompute`. El pipeline resuelve aquí el nombre guardado en
``DatasetSpec.recompute``.
"""

from collections.abc import Callable

from verification.model import ResultadoRecompute
from verification.recompute.ande import verificar_ande
from verification.recompute.itaipu import verificar_itaipu
from verification.recompute.yacyreta import verificar_yacyreta

RECOMPUTES: dict[str, Callable[[list[dict], dict | None], ResultadoRecompute]] = {
    "ande": verificar_ande,
    "itaipu": verificar_itaipu,
    "yacyreta": verificar_yacyreta,
}
