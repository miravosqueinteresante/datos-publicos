"""Línea de comandos del sistema de verificación.

Uso: ``python -m verification [--dataset NOMBRE] [--offline]``.

En esta etapa solo ``--offline`` está implementado: valida los datasets sin
descargar fuentes (N1 estructural de los registros; los objetos quedan como
``no_ejecutado`` hasta que existan sus chequeos). Sin ``--dataset`` recorre los
8 datasets registrados.
"""

import argparse
import sys
from collections import Counter

from verification.checks import chequeos_estructurales
from verification.datasets import DATASETS, cargar
from verification.model import Hallazgo

FORMATO_REGISTROS = "registros"
FORMATO_OBJETO = "objeto"
NIVEL = "N1"
FALLA = "falla"
NO_EJECUTADO = "no_ejecutado"


def chequeos_offline(spec, obj):
    """Hallazgos verificables sin red para ``spec`` sobre ``obj``.

    Los datasets de registros pasan por N1 estructural. Los de objeto aún no
    tienen chequeos: se informan como no ejecutados en lugar de fallar.
    """
    if spec.formato == FORMATO_REGISTROS:
        return chequeos_estructurales(obj)
    if spec.formato == FORMATO_OBJETO:
        return [Hallazgo("pendiente", NIVEL, NO_EJECUTADO, "chequeos de objeto pendientes")]
    return [Hallazgo("formato", NIVEL, FALLA, f"formato desconocido: {spec.formato!r}")]


def _resumen(hallazgos, registros=None):
    """Texto agregado de una línea para ``hallazgos``."""
    fallas = [h for h in hallazgos if h.resultado == FALLA]
    if fallas:
        conteo = Counter(h.check for h in fallas)
        detalle = ", ".join(f"{check}: {n}" for check, n in sorted(conteo.items()))
        return f"falla ({len(fallas)} hallazgos: {detalle})"
    pendientes = [h for h in hallazgos if h.resultado == NO_EJECUTADO]
    if pendientes:
        motivos = "; ".join(sorted({h.detalle for h in pendientes}))
        return f"no ejecutado ({motivos})"
    if registros is not None:
        return f"ok ({registros} registros)"
    return "ok"


def _parser():
    parser = argparse.ArgumentParser(
        prog="python -m verification",
        description="Verifica los datos publicados de MuchoTexto Data.",
    )
    parser.add_argument("--dataset", help="dataset a verificar (por defecto, todos los registrados)")
    parser.add_argument("--offline", action="store_true", help="verifica sin descargar fuentes")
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

    if not args.offline:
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
        bloqueantes += sum(1 for h in hallazgos if h.resultado == FALLA)
        registros = len(obj) if spec.formato == FORMATO_REGISTROS else None
        print(f"{nombre}: {_resumen(hallazgos, registros)}")
    return 1 if bloqueantes else 0
