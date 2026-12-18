"""Manifiesto de evidencia de una corrida de verificación.

El manifiesto (spec §5.3) acompaña al JSON publicado en
``data/verificacion/<dataset>.json`` y registra el hash del dato, el momento de
la verificación, la herramienta, la evidencia de fuentes, los chequeos
agregados, un resumen del dataset y los motivos por registro.

:func:`verificar_offline` contrasta un manifiesto con el JSON publicado sin
descargar nada: un manifiesto ausente queda ``no_ejecutado``; un hash distinto o
un resumen/estado inconsistente es ``falla``, para que el deploy no publique
datos sin evidencia.
"""

import hashlib
import json
import os
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from verification import __version__
from verification.datasets import DatasetSpec
from verification.estados import EN_CONFLICTO, NIVELES_BLOQUEANTES, REQUIERE_REVISION
from verification.model import Hallazgo, ResultadoRecompute

# El manifiesto es la evidencia de la corrida (N4 en el spec). A diferencia de
# una fuente inalcanzable, un manifiesto que no coincide con el dato publicado
# sí es compuerta: el deploy no publica sin evidencia (decisión del proyecto).
NIVEL = "N4"
N3 = "N3"
N1 = "N1"
FALLA = "falla"
NO_EJECUTADO = "no_ejecutado"
OK = "ok"

BLOQUE = 1 << 20  # 1 MiB por lectura al hashear
FORMATO_UTC = "%Y-%m-%dT%H:%M:%SZ"


def sha256_archivo(path: str | Path) -> str:
    """Devuelve el SHA-256 hexadecimal de los bytes del archivo ``path``."""
    digest = hashlib.sha256()
    with open(path, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(BLOQUE), b""):
            digest.update(bloque)
    return digest.hexdigest()


def sha256_json(obj: object) -> str:
    """SHA-256 hexadecimal del contenido JSON canónico de ``obj``.

    Serializa con claves ordenadas y sin espacios para que el hash dependa solo
    del contenido y no de la indentación ni del fin de línea del archivo.
    """
    texto = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _ahora_utc() -> str:
    """Instante actual en UTC con formato ISO 8601 terminado en ``Z``."""
    return datetime.now(timezone.utc).strftime(FORMATO_UTC)


def _acumular_estados(obj: object, conteo: Counter) -> None:
    """Cuenta recursivamente los ``estado_verificacion`` de una estructura JSON."""
    if isinstance(obj, dict):
        estado = obj.get("estado_verificacion")
        if isinstance(estado, str):
            conteo[estado] += 1
        for valor in obj.values():
            _acumular_estados(valor, conteo)
    elif isinstance(obj, list):
        for item in obj:
            _acumular_estados(item, conteo)


def _contar_estados(obj: object) -> dict[str, int]:
    """Devuelve ``{estado: cantidad}`` ordenado por estado."""
    conteo: Counter = Counter()
    _acumular_estados(obj, conteo)
    return dict(sorted(conteo.items()))


def _acumular_ids(obj: object, encontrados: set[str]) -> None:
    """Junta recursivamente los ``id`` de una estructura JSON como texto."""
    if isinstance(obj, dict):
        rid = obj.get("id")
        if rid is not None and not isinstance(rid, (dict, list)):
            encontrados.add(str(rid))
        for valor in obj.values():
            _acumular_ids(valor, encontrados)
    elif isinstance(obj, list):
        for item in obj:
            _acumular_ids(item, encontrados)


def _ids(obj: object) -> set[str]:
    """Ids presentes en ``obj`` (normalizados a texto para comparar con motivos)."""
    encontrados: set[str] = set()
    _acumular_ids(obj, encontrados)
    return encontrados


def _check_recompute(recompute: ResultadoRecompute) -> dict:
    """Entrada ``checks`` agregada de un recálculo N3."""
    if recompute.no_ejecutado is not None:
        return {
            "id": recompute.check,
            "nivel": N3,
            "resultado": NO_EJECUTADO,
            "detalle": recompute.no_ejecutado,
        }
    total = len(recompute.cubiertos)
    discrepancias = len(recompute.discrepancias)
    if discrepancias:
        coinciden = max(0, total - discrepancias)
        return {
            "id": recompute.check,
            "nivel": N3,
            "resultado": FALLA,
            "detalle": f"{coinciden}/{total} coinciden, {discrepancias} discrepancias",
        }
    return {
        "id": recompute.check,
        "nivel": N3,
        "resultado": OK,
        "detalle": f"{total}/{total} coinciden",
    }


def _checks(
    hallazgos: list[Hallazgo],
    recomputes: list[ResultadoRecompute],
    registros: int,
) -> list[dict]:
    """Agrega hallazgos y recálculos en la lista ``checks`` del manifiesto.

    Se agrupa por ``(check, nivel)``: nunca se guarda una entrada por registro.
    Si N1 no emitió hallazgos y hay registros, se deja constancia de que corrió
    en limpio.
    """
    entradas: list[dict] = []
    grupos: dict[tuple[str, str], list[Hallazgo]] = {}
    for hallazgo in hallazgos:
        grupos.setdefault((hallazgo.check, hallazgo.nivel), []).append(hallazgo)
    for (check, nivel), grupo in grupos.items():
        detalles: Counter = Counter(h.detalle for h in grupo)
        detalle = "; ".join(
            f"{texto} (x{n})" if n > 1 else texto for texto, n in detalles.items()
        )
        entradas.append(
            {
                "id": check,
                "nivel": nivel,
                "resultado": FALLA if any(h.resultado == FALLA for h in grupo) else NO_EJECUTADO,
                "detalle": detalle,
            }
        )
    if registros and not any(h.nivel == N1 for h in hallazgos):
        entradas.append(
            {"id": "N1-schema", "nivel": N1, "resultado": OK, "detalle": f"{registros} registros"}
        )
    for recompute in recomputes:
        entradas.append(_check_recompute(recompute))
    return sorted(entradas, key=lambda entrada: (entrada["nivel"], entrada["id"]))


def _motivos(
    records: list[dict],
    hallazgos: list[Hallazgo],
    recomputes: list[ResultadoRecompute],
) -> dict[str, list[str]]:
    """Motivos por id de los registros que quedaron ``requiere_revision`` o ``en_conflicto``.

    Cada registro recibe solo los motivos de su estado: las fallas N1/N2 para
    ``requiere_revision`` y las discrepancias N3 para ``en_conflicto`` (el resto
    de la evidencia queda agregada en ``checks``).
    """
    por_estado = {
        str(registro.get("id")): registro.get("estado_verificacion")
        for registro in records
        if isinstance(registro, dict) and registro.get("id") is not None
    }
    motivos: dict[str, list[str]] = {}
    for hallazgo in hallazgos:
        if (
            hallazgo.record_id is None
            or hallazgo.resultado != FALLA
            or hallazgo.nivel not in NIVELES_BLOQUEANTES
        ):
            continue
        rid = str(hallazgo.record_id)
        if por_estado.get(rid) == REQUIERE_REVISION:
            motivos.setdefault(rid, []).append(hallazgo.detalle)
    for recompute in recomputes:
        if recompute.no_ejecutado is not None:
            continue
        for discrepancia in recompute.discrepancias:
            if discrepancia.get("id") is None:
                continue
            rid = str(discrepancia["id"])
            if por_estado.get(rid) == EN_CONFLICTO:
                motivos.setdefault(rid, []).append(
                    f"{recompute.check}: publicado {discrepancia.get('publicado')!r} "
                    f"!= esperado {discrepancia.get('esperado')!r}"
                )
    return motivos


def construir_manifiesto(
    dataset: DatasetSpec,
    data_path: str | Path,
    records: list[dict],
    hallazgos: list[Hallazgo],
    recomputes: list[ResultadoRecompute],
    fuentes: list[dict],
    *,
    motivos: dict[str, list[str]] | None = None,
) -> dict:
    """Arma el manifiesto de evidencia de ``dataset`` según el spec §5.3.

    ``data_path`` es el JSON publicado cuyo hash se registra y ``records`` los
    registros ya verificados (con ``estado_verificacion`` asignado).
    ``fuentes`` son las evidencias N4 de las fuentes ya descargadas. Si se da
    ``motivos`` se usa tal cual (el pipeline lo obtiene de ``asignar_estados``,
    única fuente de verdad); si no, se derivan de ``records``.
    """
    with open(data_path, encoding="utf-8") as archivo:
        dato = json.load(archivo)
    return {
        "dataset": dataset.ruta,
        "sha256_dato": sha256_json(dato),
        "verificado_en": _ahora_utc(),
        "herramienta": f"verification {__version__}",
        "fuentes": [dict(fuente) for fuente in fuentes],
        "checks": _checks(hallazgos, recomputes, len(records)),
        "resumen": {"registros": len(records), "estados": _contar_estados(records)},
        "motivos": dict(motivos) if motivos is not None else _motivos(records, hallazgos, recomputes),
    }


def escribir_manifiesto(path: str | Path, manifiesto: dict) -> None:
    """Escribe ``manifiesto`` como JSON UTF-8 en ``path`` de forma atómica."""
    destino = Path(path)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, temporal = tempfile.mkstemp(
        dir=destino.parent, prefix=f"{destino.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as archivo:
            json.dump(manifiesto, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
        os.replace(temporal, destino)
    except BaseException:
        if os.path.exists(temporal):
            os.unlink(temporal)
        raise


def leer_manifiesto(path: str | Path) -> dict:
    """Lee el manifiesto JSON de ``path``."""
    with open(path, encoding="utf-8") as archivo:
        return json.load(archivo)


def ruta_manifiesto(nombre: str, base: str | Path = "data/verificacion") -> str:
    """Ruta del manifiesto de ``nombre`` dentro de ``base``."""
    return str(Path(base) / f"{nombre}.json")


def verificar_offline(
    dataset: DatasetSpec,
    data_path: str | Path,
    base: str | Path = "data/verificacion",
) -> list[Hallazgo]:
    """Contrasta el manifiesto de ``dataset`` con el JSON publicado, sin red.

    - Manifiesto ausente: un único hallazgo ``no_ejecutado`` (no es falla).
    - Hash del dato distinto: ``falla`` (el manifiesto está desactualizado).
    - Conteo de estados (o de registros) distinto del resumen: ``falla``.
    - Motivo indexado por un id que no existe en el JSON: ``falla``.

    Propaga ``OSError`` si ``data_path`` no se puede leer.
    """
    ruta = ruta_manifiesto(dataset.nombre, base)
    if not Path(ruta).is_file():
        return [
            Hallazgo(
                "manifiesto-ausente",
                NIVEL,
                NO_EJECUTADO,
                f"manifiesto ausente: {ruta}",
            )
        ]
    try:
        manifiesto = leer_manifiesto(ruta)
    except (OSError, json.JSONDecodeError) as exc:
        return [
            Hallazgo("manifiesto-ilegible", NIVEL, FALLA, f"no se pudo leer el manifiesto: {exc}")
        ]

    hallazgos: list[Hallazgo] = []

    with open(data_path, encoding="utf-8") as archivo:
        dato = json.load(archivo)
    sha = sha256_json(dato)
    esperado = manifiesto.get("sha256_dato")
    if sha != esperado:
        hallazgos.append(
            Hallazgo(
                "manifiesto-hash",
                NIVEL,
                FALLA,
                f"hash del dato publicado no coincide con el manifiesto: {sha} != {esperado}",
            )
        )

    resumen = manifiesto.get("resumen")
    resumen = resumen if isinstance(resumen, dict) else {}

    estados_manifiesto = resumen.get("estados")
    estados_manifiesto = estados_manifiesto if isinstance(estados_manifiesto, dict) else {}
    estados_dato = _contar_estados(dato)
    if estados_dato != estados_manifiesto:
        hallazgos.append(
            Hallazgo(
                "manifiesto-estados",
                NIVEL,
                FALLA,
                "estado de verificación no coincide con el resumen del manifiesto: "
                f"{estados_dato} != {estados_manifiesto}",
            )
        )

    if isinstance(dato, list):
        registros_manifiesto = resumen.get("registros")
        if registros_manifiesto != len(dato):
            hallazgos.append(
                Hallazgo(
                    "manifiesto-registros",
                    NIVEL,
                    FALLA,
                    "cantidad de registros no coincide con el manifiesto: "
                    f"{len(dato)} != {registros_manifiesto}",
                )
            )

    ids = _ids(dato)
    motivos = manifiesto.get("motivos")
    motivos = motivos if isinstance(motivos, dict) else {}
    for rid in motivos:
        if rid not in ids:
            hallazgos.append(
                Hallazgo(
                    "manifiesto-motivos",
                    NIVEL,
                    FALLA,
                    f"motivo para id inexistente en el JSON: {rid!r}",
                )
            )

    return hallazgos
