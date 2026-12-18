"""Recuento N3 independiente de los reclamos municipales publicados.

Este módulo relee los cuatro XLSX originales de la Municipalidad de Asunción
con ``openpyxl`` (solo en modo local, por eso el import es perezoso) y
reconstruye los conteos publicados: incluye las filas con datos cuyo
``Nro Reclamo`` no es None y clasifica cada una como pendiente o finalizada
según la columna ``Estado`` (con el nombre de la hoja como valor por defecto).
El resultado se contrasta contra los KPIs publicados en
``www/datos/reclamos.json``. Si la carpeta fuente no está en el contexto, o si
algún archivo falta o no se puede leer, el chequeo queda ``no_ejecutado`` con
el motivo y nunca lanza.
"""

import os
import unicodedata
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
COLUMNA_ESTADO = "Estado"
TOLERANCIA_TASA = 0.1


def _normalizar(valor):
    """Texto en mayúsculas, sin acentos y con los espacios colapsados."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFD", str(valor))
    sin_acentos = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(sin_acentos.split()).upper()


def _indice_columna(encabezado, nombre):
    """Índice de ``nombre`` en el encabezado, ignorando mayúsculas y espacios."""
    objetivo = " ".join(nombre.split()).upper()
    for indice, celda in enumerate(encabezado):
        if celda is not None and " ".join(str(celda).split()).upper() == objetivo:
            return indice
    return None


def _contar_hoja(hoja, estado_defecto, conteo):
    """Acumula en ``conteo`` las filas con datos de la hoja.

    Se salta solo las filas completamente vacías y las filas cuyo
    ``Nro Reclamo`` es None (la población que usa el generador publicado).
    El estado sale de la columna ``Estado`` normalizada; si está vacía o
    ausente se usa ``estado_defecto`` (el nombre de la hoja). Las filas con
    ``Nro Reclamo`` vacío se cuentan igual y se anotan en ``filas_sin_nro``.
    """
    filas = hoja.iter_rows(values_only=True)
    encabezado = next(filas, None)
    if encabezado is None:
        return
    indice_nro = _indice_columna(encabezado, COLUMNA_NRO)
    if indice_nro is None:
        raise ValueError(f"la hoja {hoja.title!r} no tiene la columna {COLUMNA_NRO!r}")
    indice_estado = _indice_columna(encabezado, COLUMNA_ESTADO)
    for fila in filas:
        if all(celda is None or str(celda).strip() == "" for celda in fila):
            continue
        nro = fila[indice_nro] if indice_nro < len(fila) else None
        if nro is None:
            continue
        conteo["total"] += 1
        if not str(nro).strip():
            conteo["filas_sin_nro"] += 1
        estado = ""
        if indice_estado is not None and indice_estado < len(fila):
            estado = _normalizar(fila[indice_estado])
        estado = estado or estado_defecto
        if estado == "PENDIENTE":
            conteo["pendientes"] += 1
        elif estado == "FINALIZADO":
            conteo["finalizados"] += 1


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
    """Recuenta los cuatro XLSX y devuelve los acumuladores.

    Un archivo que no se puede abrir o leer lanza ``ValueError`` con el motivo.
    Una hoja ausente cuenta 0.
    """
    import openpyxl  # Solo en modo local: el chequeo offline no necesita esto.

    conteo = {"total": 0, "pendientes": 0, "finalizados": 0, "filas_sin_nro": 0}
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
                _contar_hoja(hoja, "PENDIENTE", conteo)
            hoja = _buscar_hoja(libro, HOJAS_FINALIZADOS)
            if hoja is not None:
                _contar_hoja(hoja, "FINALIZADO", conteo)
        except Exception as exc:
            raise ValueError(
                f"no se pudo leer {nombre}: {_motivo(exc, carpeta)}"
            ) from exc
        finally:
            libro.close()
    return conteo


def recontar(carpeta) -> dict:
    """Recuenta los XLSX y devuelve los KPIs propios más las anomalías.

    ``carpeta`` es la carpeta local con los cuatro XLSX. El resultado tiene
    ``total``, ``pendientes``, ``finalizados`` y ``tasa_resolucion``, más
    ``filas_sin_nro``: filas incluidas cuyo ``Nro Reclamo`` estaba vacío (el
    generador publicado también las cuenta, pero la anomalía debe quedar a la
    vista sin convertirse en una discrepancia falsa). Lanza ``ValueError`` si
    falta un archivo o no se puede leer.
    """
    conteo = _contar_archivos(Path(carpeta))
    total = conteo["total"]
    return {
        "total": total,
        "pendientes": conteo["pendientes"],
        "finalizados": conteo["finalizados"],
        "tasa_resolucion": round(conteo["finalizados"] / total * 100, 1) if total else 0.0,
        "filas_sin_nro": conteo["filas_sin_nro"],
    }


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
    ``recalculado``. El detalle del recuento (incluidas las filas sin
    ``Nro Reclamo``) está disponible en :func:`recontar`.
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
        propios = recontar(carpeta)
    except ValueError as exc:
        return ResultadoRecompute(CHECK, set(), [], no_ejecutado=str(exc))

    recalculados = {
        "total": propios["total"],
        "pendientes": propios["pendientes"],
        "finalizados": propios["finalizados"],
        "tasa_resolucion": propios["tasa_resolucion"],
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
