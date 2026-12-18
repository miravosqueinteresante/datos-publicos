"""Registro de los datasets públicos que verifica MuchoTexto Data.

Cada entrada de :data:`DATASETS` describe dónde vive un JSON publicado, cómo
está estructurado (``registros`` es una lista de registros; ``objeto`` es un
documento con secciones) y qué verificadores aplican. Las rutas son relativas
a la raíz del repositorio.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class DatasetSpec:
    """Metadatos de verificación de un dataset publicado.

    ``invariantes`` nombra los invariantes N2 aplicables, ``recompute`` es la
    función de recálculo N3, el nombre con que figura en ``RECOMPUTES`` (o
    ``None`` si el dataset no se recalcula),
    ``fuente_urls`` las fuentes oficiales de las que se deriva, ``derivado_de``
    el dataset del que hereda la verificación y ``local`` indica que la fuente
    vive fuera del repositorio (datasets municipales).
    """

    nombre: str
    ruta: str
    formato: str
    invariantes: tuple[str, ...] = ()
    recompute: Callable | str | None = None
    fuente_urls: tuple[str, ...] = ()
    derivado_de: str | None = None
    local: bool = False


DATASETS = {
    "ande": DatasetSpec("ande", "www/datos/ande-indicadores.json", "registros", recompute="ande"),
    "ande-mvp": DatasetSpec("ande-mvp", "www/datos/ande-indicadores-mvp.json", "registros"),
    "itaipu": DatasetSpec("itaipu", "www/datos/itaipu-indicadores.json", "registros", recompute="itaipu"),
    "yacyreta": DatasetSpec("yacyreta", "www/datos/yacyreta-indicadores.json", "registros", recompute="yacyreta"),
    "reclamos": DatasetSpec("reclamos", "www/datos/reclamos.json", "objeto"),
    "arbolado": DatasetSpec("arbolado", "www/datos/arbolado.json", "objeto"),
    "emergencia": DatasetSpec("emergencia", "www/datos/emergencia.json", "objeto"),
    "grafo": DatasetSpec("grafo", "www/datos/grafo.json", "objeto"),
}


def cargar(nombre: str) -> tuple[DatasetSpec, object]:
    """Devuelve ``(spec, objeto)`` del dataset ``nombre`` leído del disco.

    Las rutas de :data:`DATASETS` son relativas a la raíz del repositorio.
    Lanza ``KeyError`` si el dataset no está registrado.
    """
    spec = DATASETS[nombre]
    ruta = Path(spec.ruta)
    if not ruta.is_absolute():
        ruta = RAIZ / ruta
    with ruta.open(encoding="utf-8") as archivo:
        return spec, json.load(archivo)
