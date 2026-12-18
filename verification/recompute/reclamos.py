"""Recuento N3 independiente de los reclamos municipales publicados.

Este módulo relee los cuatro XLSX originales de la Municipalidad de Asunción
con ``openpyxl`` (solo en modo local, por eso el import es perezoso) y cuenta
las filas con ``Nro Reclamo`` no vacío de las hojas de pendientes y de
finalizados. El resultado se contrasta contra los KPIs publicados en
``www/datos/reclamos.json``. Si la carpeta fuente no está en el contexto, o si
algún archivo falta o no se puede leer, el chequeo queda ``no_ejecutado`` con
el motivo y nunca lanza.
"""

import os
from pathlib import Path

from verification.model import ResultadoRecompute

CHECK = "N3-recuento-reclamos"

# Los cuatro archivos que entrega la Municipalidad (2023 a 2026).
ARCHIVOS = (
    "1790948115_1_AO2023.xlsx",
    "1790948115_2_AO2024.xlsx",
    "1790948115_3_AO2025.xlsx",
    "1790948115_4_AO2026.xlsx",
)

# Variantes de nombre de hoja observadas: 2025 usa el singular.
HOJAS_PENDIENTES = ("PENDIENTES", "PENDIENTE")
HOJAS_FINALIZADOS = ("FINALIZADOS", "FINALIZADO")
COLUMNA_NRO = "Nro Reclamo"
TOLERANCIA_TASA = 0.1


def _indice_columna(encabezado, nombre):
    """Índice de ``nombre`` en el encabezado, ignorando mayúsculas y espacios."""
    objetivo = " ".join(nombre.split()).upper()
    for indice, celda in enumerate(encabezado):
        if celda is not None and " ".join(str(celda).split()).upper() == objetivo:
            return indice
    return None


def _contar_hoja(hoja):
    """Cuenta las filas de la hoja con ``Nro Reclamo`` no vacío."""
    filas = hoja.iter_rows(values_only=True)
    encabezado = next(filas, None)
    if encabezado is None:
        return 0
    indice = _indice_columna(encabezado, COLUMNA_NRO)
    if indice is None:
        raise ValueError(f"la hoja {hoja.title!r} no tiene la columna {COLUMNA_NRO!r}")
    total = 0
    for fila in filas:
        if indice < len(fila):
            valor = fila[indice]
            if valor is not None and str(valor).strip():
                total += 1
    return total


def _buscar_hoja(libro, nombres):
    """Primera hoja del libro cuyo nombre esté en ``nombres``, o None."""
    for nombre in nombres:
        if nombre in libro.sheetnames:
            return libro[nombre]
    return None


def _motivo(exc, carpeta):
    """Texto del error sin exponer la ruta local de la carpeta fuente."""
    texto = str(exc).strip() or type(exc).__name__
    return texto.replace(str(carpeta), "<fuente>")


def _contar_archivos(carpeta):
    """Suma pendientes y finalizados de los cuatro XLSX.

    Un archivo que no se puede abrir o leer lanza ``ValueError`` con el motivo.
    Una hoja ausente cuenta 0.
    """
    import openpyxl  # Solo en modo local: el chequeo offline no necesita esto.

    pendientes = 0
    finalizados = 0
    for nombre in ARCHIVOS:
        ruta = carpeta / nombre
        try:
            libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        except Exception as exc:  # openpyxl puede lanzar muchos tipos distintos
            raise ValueError(
                f"no se pudo abrir {nombre}: {_motivo(exc, carpeta)}"
            ) from exc
        try:
            hoja = _buscar_hoja(libro, HOJAS_PENDIENTES)
            if hoja is not None:
                pendientes += _contar_hoja(hoja)
            hoja = _buscar_hoja(libro, HOJAS_FINALIZADOS)
            if hoja is not None:
                finalizados += _contar_hoja(hoja)
        except Exception as exc:
            raise ValueError(
                f"no se pudo leer {nombre}: {_motivo(exc, carpeta)}"
            ) from exc
        finally:
            libro.close()
    return pendientes, finalizados


def _es_numero(valor):
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _coincide(campo, publicado, recalculado):
    """Compara un KPI: la tasa con tolerancia, los conteos exactos."""
    if not _es_numero(publicado):
        return False
    if campo == "tasa_resolucion":
        return abs(publicado - recalculado) <= TOLERANCIA_TASA
    return publicado == recalculado


def verificar_reclamos(publicado: dict, contexto: dict) -> ResultadoRecompute:
    """Contrasta los KPIs de reclamos contra un recuento propio de los XLSX.

    ``contexto["local_sources"]`` es la carpeta local con los cuatro XLSX. Sin
    ella, o si falta algún archivo o no se puede leer, devuelve
    ``no_ejecutado`` con el motivo. Compara ``total``, ``pendientes``,
    ``finalizados`` y ``tasa_resolucion`` (tolerancia 0.1) contra
    ``publicado["kpis"]``; cada campo que coincide suma a ``cubiertos`` y cada
    diferencia queda en ``discrepancias`` como ``campo``, ``publicado`` y
    ``recalculado``.
    """
    if not isinstance(contexto, dict) or not contexto.get("local_sources"):
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado="sin carpeta local_sources en el contexto"
        )
    fuente = contexto["local_sources"]
    if not isinstance(fuente, (str, os.PathLike)):
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado="local_sources no es una ruta de carpeta"
        )
    kpis = publicado.get("kpis") if isinstance(publicado, dict) else None
    if not isinstance(kpis, dict):
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado="el JSON publicado no tiene kpis"
        )

    carpeta = Path(fuente)
    for nombre in ARCHIVOS:
        if not (carpeta / nombre).is_file():
            return ResultadoRecompute(
                CHECK,
                set(),
                [],
                no_ejecutado=f"falta el archivo {nombre} en local_sources",
            )
    try:
        pendientes, finalizados = _contar_archivos(carpeta)
    except ValueError as exc:
        return ResultadoRecompute(CHECK, set(), [], no_ejecutado=str(exc))

    total = pendientes + finalizados
    recalculados = {
        "total": total,
        "pendientes": pendientes,
        "finalizados": finalizados,
        "tasa_resolucion": round(finalizados / total * 100, 1) if total else 0.0,
    }
    cubiertos = set()
    discrepancias = []
    for campo, recalculado in recalculados.items():
        valor = kpis.get(campo)
        if _coincide(campo, valor, recalculado):
            cubiertos.add(campo)
        else:
            discrepancias.append(
                {"campo": campo, "publicado": valor, "recalculado": recalculado}
            )
    return ResultadoRecompute(CHECK, cubiertos, discrepancias)
