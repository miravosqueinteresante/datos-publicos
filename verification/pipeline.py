"""Pipeline fail-closed de verificación y publicación de un dataset.

Ejecuta en orden los chequeos disponibles (N1 estructural, N2 invariantes, N3
recálculo y N4 evidencia de fuentes), aplica las excepciones conocidas y asigna
``estado_verificacion`` a cada registro. Si queda alguna falla no exceptuada
(apunte o no a un registro) o alguna discrepancia N3, lanza
:class:`VerificacionError` sin tocar el JSON publicado: el sitio conserva la
última versión buena. Solo si todo pasa se escriben el JSON y su manifiesto,
ambos de forma atómica.

Las excepciones de ``conocidos.json`` únicamente evitan que una falla bloquee
la publicación; no cubren discrepancias N3 ni borran el motivo del registro,
que igual queda marcado para revisión. Una entrada solo aplica si nombra el
dataset, el check, un motivo y una fecha.
"""

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from verification.checks import chequeos_estructurales
from verification.datasets import DATASETS, DatasetSpec
from verification.estados import asignar_estados
from verification.invariantes import invariantes
from verification.manifiesto import construir_manifiesto, escribir_manifiesto, ruta_manifiesto
from verification.model import Hallazgo, ResultadoRecompute
from verification.recompute import RECOMPUTES

FALLA = "falla"


class VerificacionError(RuntimeError):
    """La verificación encontró un problema bloqueante: no se publica nada."""


def _excepciones(conocidos_path: str | os.PathLike) -> list[dict]:
    """Entradas de excepción declaradas en ``conocidos.json``.

    Un archivo ausente equivale a no tener excepciones (postura estricta por
    defecto). Las entradas que no sean objetos se descartan.
    """
    if not os.path.exists(conocidos_path):
        return []
    with open(conocidos_path, encoding="utf-8") as archivo:
        dato = json.load(archivo)
    excepciones = dato.get("excepciones", []) if isinstance(dato, dict) else []
    return [entrada for entrada in excepciones if isinstance(entrada, dict)]


def _es_conocida(hallazgo: Hallazgo, dataset: str, excepciones: list[dict]) -> bool:
    """True si una excepción completa y documentada cubre ``hallazgo``.

    La entrada debe nombrar el dataset y el check, y traer motivo y fecha: una
    excepción incompleta no degrada la falla.
    """
    return any(
        entrada.get("dataset") == dataset
        and entrada.get("check") == hallazgo.check
        and entrada.get("motivo")
        and entrada.get("fecha")
        for entrada in excepciones
    )


def _es_bloqueante(hallazgo: Hallazgo, dataset: str, excepciones: list[dict]) -> bool:
    """True si ``hallazgo`` impide publicar.

    Bloquea toda falla (``resultado == "falla"``), apunte o no a un registro;
    eso incluye las fallas del manifiesto, que son de nivel N4. Nunca se usa el
    nivel N4 como criterio: la evidencia de fuentes no es una falla.
    """
    if hallazgo.resultado != FALLA:
        return False
    return not _es_conocida(hallazgo, dataset, excepciones)


def _resolver_recompute(spec: DatasetSpec) -> Callable | None:
    """Función N3 del spec, resolviendo un nombre contra :data:`RECOMPUTES`."""
    recompute = spec.recompute
    if recompute is None or callable(recompute):
        return recompute
    return RECOMPUTES[recompute]


def _recomputes(spec: DatasetSpec, records: list[dict], contexto: dict | None):
    """Recálculos N3 a usar cuando el llamador no los provee."""
    funcion = _resolver_recompute(spec)
    if funcion is None:
        return []
    return [funcion(records, contexto)]


def _escribir_json_atomico(path: str | os.PathLike, dato: object) -> None:
    """Escribe ``dato`` como JSON UTF-8 en ``path`` mediante ``.tmp`` + replace."""
    destino = Path(path)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, temporal = tempfile.mkstemp(
        dir=destino.parent, prefix=f"{destino.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as archivo:
            json.dump(dato, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
        os.replace(temporal, destino)
    except BaseException:
        if os.path.exists(temporal):
            os.unlink(temporal)
        raise


def verificar_y_publicar(
    nombre: str,
    records: list[dict],
    out_path: str | os.PathLike,
    *,
    contexto: dict | None = None,
    fuentes: list[dict] | None = None,
    recomputes: list[ResultadoRecompute] | None = None,
    manifiesto_dir: str | os.PathLike = "data/verificacion",
    conocidos_path: str | os.PathLike = "verification/conocidos.json",
    spec: DatasetSpec | None = None,
    hallazgos_extra: list[Hallazgo] | None = None,
) -> dict:
    """Verifica ``records`` y, si nada bloquea, publica el JSON y su manifiesto.

    ``spec`` es el :class:`DatasetSpec` del dataset (por defecto se busca en
    :data:`DATASETS`). ``recomputes`` permite inyectar resultados N3 ya
    calculados; si es ``None`` se ejecuta el recálculo del spec con
    ``contexto``. ``fuentes`` es la evidencia N4 opcional. ``hallazgos_extra``
    agrega hallazgos de chequeos externos al pipeline.

    Devuelve el manifiesto escrito. Lanza :class:`VerificacionError` si hay
    alguna falla bloqueante o algún registro ``requiere_revision`` /
    ``en_conflicto``; en ese caso ``out_path`` no se modifica.
    """
    if spec is None:
        spec = DATASETS[nombre]

    hallazgos: list[Hallazgo] = chequeos_estructurales(records)
    hallazgos += invariantes(nombre, records)
    if recomputes is None:
        recomputes = _recomputes(spec, records, contexto)
    if hallazgos_extra:
        hallazgos += hallazgos_extra

    verificados, motivos = asignar_estados(records, hallazgos, recomputes)

    excepciones = _excepciones(conocidos_path)
    bloqueantes = [h for h in hallazgos if _es_bloqueante(h, nombre, excepciones)]
    discrepancias = [
        discrepancia
        for recompute in recomputes
        if recompute.no_ejecutado is None
        for discrepancia in recompute.discrepancias
    ]
    if bloqueantes or discrepancias:
        checks = sorted(
            {h.check for h in bloqueantes}
            | {recompute.check for recompute in recomputes if recompute.discrepancias}
        )
        ids = sorted(
            {str(h.record_id) for h in bloqueantes if h.record_id is not None}
            | {str(d.get("id")) for d in discrepancias if d.get("id") is not None}
        )
        raise VerificacionError(
            f"verificación bloqueante para {nombre!r}: "
            f"checks={checks}, registros={ids}; no se publicó {out_path}"
        )

    _escribir_json_atomico(out_path, verificados)
    manifiesto = construir_manifiesto(
        spec,
        out_path,
        verificados,
        hallazgos,
        recomputes,
        fuentes or [],
        motivos=motivos,
    )
    escribir_manifiesto(ruta_manifiesto(nombre, manifiesto_dir), manifiesto)
    return manifiesto
