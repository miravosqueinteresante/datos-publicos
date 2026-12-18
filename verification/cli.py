"""Línea de comandos del sistema de verificación.

Uso:

- ``python -m verification --offline``: valida todos los datasets sin
  descargar fuentes. Los de registros pasan por N1 estructural; los objetos
  municipales, por sus chequeos de sumas internas e integridad referencial, y
  además se contrasta su manifiesto local (ausente = ``no_ejecutado``, hash
  distinto = ``falla``).
- ``python -m verification --dataset NOMBRE --write-manifest``: verifica un
  objeto y escribe ``data/verificacion/<dataset>.json`` con el hash del dato y
  los checks ejecutados.
- ``python -m verification --dataset reclamos --local-sources RUTA
  --write-manifest``: además reconta los XLSX de la carpeta local (N3) e
  incluye el resultado en el manifiesto.

Sin ``--dataset`` se recorren los 8 datasets registrados.
"""

import argparse
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from verification import __version__
from verification.checks import chequeos_estructurales, chequeos_objeto
from verification.datasets import DATASETS, RAIZ, cargar
from verification.manifiesto import (
    escribir_manifiesto,
    ruta_manifiesto,
    sha256_archivo,
    verificar_offline,
)
from verification.model import Hallazgo
from verification.recompute.reclamos import verificar_reclamos

FORMATO_REGISTROS = "registros"
FORMATO_OBJETO = "objeto"
NIVEL = "N1"
N3 = "N3"
FALLA = "falla"
OK = "ok"
NO_EJECUTADO = "no_ejecutado"
FORMATO_UTC = "%Y-%m-%dT%H:%M:%SZ"
MANIFIESTOS_DIR = "data/verificacion"


def chequeos_offline(spec, obj):
    """Hallazgos verificables sin red para ``spec`` sobre ``obj``.

    Los datasets de registros pasan por N1 estructural; los objetos
    municipales, por :func:`chequeos_objeto`.
    """
    if spec.formato == FORMATO_REGISTROS:
        return chequeos_estructurales(obj)
    if spec.formato == FORMATO_OBJETO:
        return chequeos_objeto(spec.nombre, obj)
    return [Hallazgo("formato", NIVEL, FALLA, f"formato desconocido: {spec.formato!r}")]


def _resumen(hallazgos, registros=None, recomputes=()):
    """Texto agregado de una línea para ``hallazgos`` y recálculos."""
    fallas = [h for h in hallazgos if h.resultado == FALLA]
    if fallas:
        conteo = Counter(h.check for h in fallas)
        detalle = ", ".join(f"{check}: {n}" for check, n in sorted(conteo.items()))
        return f"falla ({len(fallas)} hallazgos: {detalle})"
    discrepancias = sum(
        len(recompute.discrepancias)
        for recompute in recomputes
        if recompute.no_ejecutado is None
    )
    if discrepancias:
        return f"falla ({discrepancias} discrepancias N3)"
    pendientes = [h for h in hallazgos if h.resultado == NO_EJECUTADO]
    if pendientes:
        motivos = "; ".join(sorted({h.detalle for h in pendientes}))
        return f"no ejecutado ({motivos})"
    if registros is not None:
        return f"ok ({registros} registros)"
    return "ok"


def _ruta_dato(spec):
    """Ruta absoluta del JSON publicado de ``spec``."""
    ruta = Path(spec.ruta)
    return ruta if ruta.is_absolute() else RAIZ / ruta


def _check_recompute(recompute):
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
        return {
            "id": recompute.check,
            "nivel": N3,
            "resultado": FALLA,
            "detalle": f"{total} campos coinciden, {discrepancias} discrepancias",
        }
    return {
        "id": recompute.check,
        "nivel": N3,
        "resultado": OK,
        "detalle": f"{total} campos coinciden",
    }


def _checks_objeto(hallazgos, recomputes):
    """Agrega hallazgos y recálculos en la lista ``checks`` del manifiesto.

    Se agrupa por ``(check, nivel)``: nunca se guarda una entrada por regla
    incumplida. Si no hubo hallazgos N1 se deja constancia de que los chequeos
    del objeto corrieron en limpio.
    """
    entradas = []
    grupos = {}
    for hallazgo in hallazgos:
        grupos.setdefault((hallazgo.check, hallazgo.nivel), []).append(hallazgo)
    for (check, nivel), grupo in grupos.items():
        detalles = Counter(h.detalle for h in grupo)
        detalle = "; ".join(
            f"{texto} (x{n})" if n > 1 else texto for texto, n in detalles.items()
        )
        entradas.append(
            {
                "id": check,
                "nivel": nivel,
                "resultado": FALLA
                if any(h.resultado == FALLA for h in grupo)
                else grupo[0].resultado,
                "detalle": detalle,
            }
        )
    if not any(h.nivel == NIVEL for h in hallazgos):
        entradas.append(
            {
                "id": "N1-objeto",
                "nivel": NIVEL,
                "resultado": OK,
                "detalle": "sin hallazgos",
            }
        )
    for recompute in recomputes:
        entradas.append(_check_recompute(recompute))
    return sorted(entradas, key=lambda entrada: (entrada["nivel"], entrada["id"]))


def _manifiesto_objeto(spec, hallazgos, recomputes):
    """Manifiesto local de un dataset de objeto: hash del dato y checks."""
    return {
        "dataset": spec.ruta,
        "sha256_dato": sha256_archivo(_ruta_dato(spec)),
        "verificado_en": datetime.now(timezone.utc).strftime(FORMATO_UTC),
        "herramienta": f"verification {__version__}",
        "fuentes": [],
        "checks": _checks_objeto(hallazgos, recomputes),
        "resumen": {"estados": {}},
        "motivos": {},
    }


def _parser():
    parser = argparse.ArgumentParser(
        prog="python -m verification",
        description="Verifica los datos publicados de MuchoTexto Data.",
    )
    parser.add_argument("--dataset", help="dataset a verificar (por defecto, todos los registrados)")
    parser.add_argument("--offline", action="store_true", help="verifica sin descargar fuentes")
    parser.add_argument(
        "--local-sources",
        metavar="RUTA",
        help="carpeta local con los XLSX de reclamos (para el recuento N3)",
    )
    parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="escribe data/verificacion/<dataset>.json para un dataset de objeto",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Ejecuta la CLI y devuelve el código de salida (0 ok, 1 falla, 2 uso inválido)."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse sale con SystemExit; main devuelve el código
        return exc.code if isinstance(exc.code, int) else 2

    if args.dataset is not None and args.dataset not in DATASETS:
        print(f"dataset desconocido: {args.dataset}")
        return 2

    if args.write_manifest and args.dataset is None:
        print("--write-manifest requiere --dataset")
        return 2
    if args.write_manifest and DATASETS[args.dataset].formato != FORMATO_OBJETO:
        print(f"--write-manifest solo aplica a datasets de objeto: {args.dataset}")
        return 2

    if not args.offline and not args.write_manifest:
        print("el modo en línea todavía no está implementado: use --offline")
        return 2

    nombres = [args.dataset] if args.dataset else list(DATASETS)
    bloqueantes = 0
    for nombre in nombres:
        try:
            spec, obj = cargar(nombre)
        except OSError as exc:
            print(f"no se pudo leer {nombre}: {exc}", file=sys.stderr)
            return 2
        hallazgos = chequeos_offline(spec, obj)

        recomputes = []
        if nombre == "reclamos" and args.local_sources:
            recomputes.append(
                verificar_reclamos(obj, {"local_sources": args.local_sources})
            )

        fallas = sum(1 for h in hallazgos if h.resultado == FALLA)
        discrepancias = sum(
            len(recompute.discrepancias)
            for recompute in recomputes
            if recompute.no_ejecutado is None
        )

        # Fail-closed: un manifiesto con fallas legitimaría datos que no pasaron
        # la compuerta offline (que solo contrasta el hash).
        if args.write_manifest and not fallas and not discrepancias:
            escribir_manifiesto(
                ruta_manifiesto(nombre, MANIFIESTOS_DIR),
                _manifiesto_objeto(spec, hallazgos, recomputes),
            )
        elif args.write_manifest:
            print(
                f"no se escribió el manifiesto de {nombre}: hay fallas",
                file=sys.stderr,
            )

        if args.offline and spec.formato == FORMATO_OBJETO:
            hallazgos += verificar_offline(spec, _ruta_dato(spec), MANIFIESTOS_DIR)

        bloqueantes += sum(1 for h in hallazgos if h.resultado == FALLA) + discrepancias
        registros = len(obj) if spec.formato == FORMATO_REGISTROS else None
        print(f"{nombre}: {_resumen(hallazgos, registros, recomputes)}")
    return 1 if bloqueantes else 0
