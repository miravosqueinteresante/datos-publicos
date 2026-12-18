"""Verificación de datasets derivados.

Un dataset derivado (por ejemplo el subconjunto MVP de ANDE) debe ser un
subconjunto fiel de su origen ya verificado: cada registro tiene que existir en
el origen con el mismo ``valor``, ``unidad``, ``fecha_inicio`` y ``fecha_fin``.
:func:`verificar_derivado` lo contrasta por ``id`` y, solo si coincide, escribe
el manifiesto con el dataset del que se deriva y el hash del origen.
"""

import json
from pathlib import Path

from verification.datasets import DATASETS, RAIZ, DatasetSpec
from verification.manifiesto import (
    construir_manifiesto,
    escribir_manifiesto,
    ruta_manifiesto,
    sha256_archivo,
)
from verification.pipeline import VerificacionError

# Campos que un derivado debe copiar sin cambios de su origen.
CAMPOS_COMPARADOS = ("valor", "unidad", "fecha_inicio", "fecha_fin")


def _leer_registros(path: str | Path, nombre: str) -> list[dict]:
    """Lee la lista de registros JSON de ``path`` o lanza ``VerificacionError``."""
    try:
        with open(path, encoding="utf-8") as archivo:
            dato = json.load(archivo)
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificacionError(f"no se pudo leer {nombre!r} en {path}: {exc}") from exc
    if not isinstance(dato, list):
        raise VerificacionError(f"{nombre!r} no es una lista de registros: {path}")
    return dato


def _indexar(registros: list[dict], nombre: str) -> dict[str, dict]:
    """Indexa ``registros`` por ``id`` o lanza ``VerificacionError``.

    Cada registro debe ser un objeto con un ``id`` único: sin id no se puede
    contrastar contra el origen, y un id repetido podría esconder un registro
    distinto detrás de otro.
    """
    indice: dict[str, dict] = {}
    for posicion, registro in enumerate(registros):
        if not isinstance(registro, dict):
            raise VerificacionError(f"{nombre!r}: el registro {posicion} no es un objeto")
        rid = registro.get("id")
        if rid is None or isinstance(rid, (dict, list)):
            raise VerificacionError(f"{nombre!r}: el registro {posicion} no tiene un id válido")
        if rid in indice:
            raise VerificacionError(f"{nombre!r}: id duplicado {rid!r}")
        indice[rid] = registro
    return indice


def _ruta_origen(origen_nombre: str, origen_path: str | Path | None) -> Path:
    """Ruta del origen: la indicada o la registrada en :data:`DATASETS`.

    Las rutas de :data:`DATASETS` son relativas a la raíz del repositorio, así
    que se resuelven contra :data:`RAIZ` igual que en ``datasets.cargar``.
    """
    if origen_path is not None:
        return Path(origen_path)
    ruta = Path(DATASETS[origen_nombre].ruta)
    return ruta if ruta.is_absolute() else RAIZ / ruta


def _contrastar(
    derivados: dict[str, dict], origen: dict[str, dict], nombre: str, origen_nombre: str
) -> None:
    """Comprueba que cada registro derivado existe igual en el origen.

    Lanza ``VerificacionError`` ante el primer id ausente o el primer campo de
    :data:`CAMPOS_COMPARADOS` que difiera.
    """
    for rid, registro in derivados.items():
        esperado = origen.get(rid)
        if esperado is None:
            raise VerificacionError(
                f"{nombre!r}: el registro {rid!r} no existe en {origen_nombre!r}"
            )
        for campo in CAMPOS_COMPARADOS:
            if registro.get(campo) != esperado.get(campo):
                raise VerificacionError(
                    f"{nombre!r}: el registro {rid!r} difiere en {campo!r}: "
                    f"{registro.get(campo)!r} != {esperado.get(campo)!r}"
                )


def verificar_derivado(
    nombre: str,
    out_path: str | Path,
    origen_nombre: str,
    *,
    manifiesto_dir: str | Path = "data/verificacion",
    origen_path: str | Path | None = None,
) -> dict:
    """Verifica que ``out_path`` sea un subconjunto fiel de ``origen_nombre``.

    ``origen_path`` permite indicar el JSON del origen (por defecto, la ruta de
    :data:`DATASETS` para ``origen_nombre``). Compara por ``id`` los campos
    ``valor``, ``unidad``, ``fecha_inicio`` y ``fecha_fin``; si algún registro no
    existe en el origen o difiere, lanza :class:`VerificacionError` sin escribir
    el manifiesto. Si todo coincide, escribe ``<manifiesto_dir>/<nombre>.json``
    con ``derivado_de`` y el hash del origen, y lo devuelve.
    """
    ruta_origen = _ruta_origen(origen_nombre, origen_path)
    origen = _indexar(_leer_registros(ruta_origen, origen_nombre), origen_nombre)
    registros = _leer_registros(out_path, nombre)
    derivados = _indexar(registros, nombre)
    _contrastar(derivados, origen, nombre, origen_nombre)

    spec = DATASETS.get(nombre) or DatasetSpec(
        nombre, str(out_path), "registros", derivado_de=origen_nombre
    )
    manifiesto = construir_manifiesto(spec, out_path, registros, [], [], [])
    manifiesto["derivado_de"] = origen_nombre
    manifiesto["sha256_origen"] = sha256_archivo(ruta_origen)
    escribir_manifiesto(ruta_manifiesto(nombre, manifiesto_dir), manifiesto)
    return manifiesto
