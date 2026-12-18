"""Modelo de datos compartido por todos los niveles de verificación."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Hallazgo:
    """Problema (o check no ejecutado) detectado por un chequeo.

    ``check`` identifica la regla (por ejemplo ``N1-schema``), ``nivel`` el
    nivel de verificación (``N1``..``N4``), ``resultado`` el desenlace
    (``falla`` o ``no_ejecutado``) y ``record_id`` el registro afectado, si
    corresponde a uno.
    """

    check: str
    nivel: str
    resultado: str
    detalle: str
    record_id: str | None = None


@dataclass
class ResultadoRecompute:
    """Resultado de un recálculo N3 sobre un conjunto de registros.

    ``cubiertos`` son los ids que el recálculo pudo contrastar y
    ``discrepancias`` los registros donde lo publicado no coincide con lo
    esperado. Si el recálculo no pudo ejecutarse, ``no_ejecutado`` lleva el
    motivo y ``cubiertos`` queda vacío.
    """

    check: str
    cubiertos: set[str]
    discrepancias: list[dict]
    no_ejecutado: str | None = None
