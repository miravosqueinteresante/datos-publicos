"""Recálculo N3 independiente de los indicadores publicados de Itaipú.

Este módulo no reutiliza el conector: parsea el CSV crudo del ONS con la
biblioteca estándar, agrega los MW horarios por año y los convierte a GWh, y
contrasta el resultado contra cada registro publicado con una tolerancia
relativa. Si el CSV falta o no se puede parsear, el chequeo queda
``no_ejecutado`` y nunca lanza.
"""

import csv
import io
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime

from verification.model import ResultadoRecompute

CHECK = "N3-recalculo-itaipu"
TOLERANCIA_RELATIVA = 0.005
ONS_CSV_URL = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/"
    "dataset/geracao_itaipu/GERACAO_ITAIPU.csv"
)

# Columna del CSV del ONS -> indicador publicado.
COLUMNAS = {
    "val_itaipu_total": "generacion_total",
    "val_itaipu_60hz": "generacion_sector_60hz",
    "val_itaipu_50hz": "generacion_sector_50hz",
    "val_itaipu_br": "suministro_brasil",
}
COLUMNA_INSTANTE = "din_instante"
COLUMNA_50HZ = "val_itaipu_50hz"
COLUMNA_50HZ_BR = "val_itaipu_50hz_br"
COLUMNAS_REQUERIDAS = (COLUMNA_INSTANTE, *COLUMNAS, COLUMNA_50HZ_BR)


def descargar_csv(
    url: str = ONS_CSV_URL,
    fetcher: Callable[[str], bytes | str] | None = None,
    timeout: int = 120,
) -> str:
    """Descarga el CSV del ONS y devuelve su texto.

    ``fetcher`` inyecta la descarga (tests) sin tocar la red; por defecto se usa
    ``urllib.request.urlopen`` con ``timeout`` segundos. No captura errores: una
    falla de red se propaga al llamador, que decide cómo reportarla (la CLI la
    convierte en ``no_ejecutado``).
    """
    if fetcher is not None:
        data = fetcher(url)
    else:
        solicitud = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(solicitud, timeout=timeout) as respuesta:
            data = respuesta.read()
    return data.decode("utf-8") if isinstance(data, bytes) else data


def recomputar(csv_text: str) -> dict[tuple[str, int], float]:
    """Recalcula los indicadores anuales (GWh) a partir del CSV del ONS.

    Suma los MW de cada hora por año y divide por 1000 (MW·h -> GWh). El
    suministro a Paraguay es ``50 Hz - 50 Hz Brasil``. Cualquier fila inválida
    lanza ``ValueError`` con el número de fila y el motivo.
    """
    lector = csv.DictReader(io.StringIO(csv_text), delimiter=";")
    if lector.fieldnames is None:
        raise ValueError("fila 1: CSV sin encabezado")
    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in lector.fieldnames]
    if faltantes:
        raise ValueError(f"fila 1: faltan columnas {', '.join(faltantes)}")

    acumulado: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    numero = 1
    try:
        for numero, fila in enumerate(lector, start=2):
            try:
                instante = datetime.fromisoformat(fila[COLUMNA_INSTANTE])
                valores = {
                    indicador: float(fila[columna])
                    for columna, indicador in COLUMNAS.items()
                }
                valores["suministro_paraguay"] = (
                    float(fila[COLUMNA_50HZ]) - float(fila[COLUMNA_50HZ_BR])
                )
            except KeyError as exc:
                raise ValueError(f"columna ausente {exc}") from exc
            except (TypeError, ValueError) as exc:
                raise ValueError(str(exc)) from exc
            for indicador, valor in valores.items():
                acumulado[instante.year][indicador] += valor
    except csv.Error as exc:
        raise ValueError(f"fila {numero}: {exc}") from exc

    return {
        (indicador, anio): mw_horas / 1000.0
        for anio, valores in acumulado.items()
        for indicador, mw_horas in valores.items()
    }


def _anio(registro: dict) -> int | None:
    """Año de un registro a partir de ``fecha_inicio``, o None si no se puede."""
    fecha = registro.get("fecha_inicio")
    if not isinstance(fecha, str) or len(fecha) < 4 or not fecha[:4].isdigit():
        return None
    return int(fecha[:4])


def _es_numero(valor) -> bool:
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _coincide(publicado, esperado: float) -> bool:
    """Compara con tolerancia relativa; un esperado 0 exige igualdad exacta."""
    if not _es_numero(publicado):
        return False
    if esperado == 0:
        return publicado == esperado
    return abs(publicado - esperado) <= TOLERANCIA_RELATIVA * abs(esperado)


def verificar_itaipu(
    records: list[dict], contexto: dict | None = None
) -> ResultadoRecompute:
    """Contrasta los registros publicados de Itaipú contra el CSV del ONS.

    ``contexto["ons_csv"]`` es el texto crudo del CSV. Sin él, o si el CSV no se
    puede parsear, devuelve ``no_ejecutado`` con el motivo. Cada registro
    contrastable suma su id a ``cubiertos`` si coincide o a ``discrepancias``
    (con ``id``, ``publicado`` y ``esperado``) si se aleja más de la tolerancia.

    El año en curso se excluye de la comparación (ruling R19): el JSON
    publicado viene de la corrida anterior y el CSV del ONS sigue sumando horas,
    así que el agregado parcial del año jamás coincidiría y marcaría un falso
    positivo. Esos registros quedan sin cubrir (ni ascenso de estado ni
    ``en_conflicto``); los años cerrados se comparan como siempre y los
    invariantes N2 siguen aplicando a todos los años.
    """
    if not isinstance(contexto, dict) or not isinstance(contexto.get("ons_csv"), str):
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado="sin CSV del ONS en el contexto"
        )
    try:
        esperados = recomputar(contexto["ons_csv"])
    except (KeyError, ValueError, TypeError, csv.Error) as exc:
        return ResultadoRecompute(
            CHECK, set(), [], no_ejecutado=f"CSV del ONS inválido: {exc}"
        )

    anio_en_curso = date.today().year
    cubiertos = set()
    discrepancias = []
    for registro in records:
        anio = _anio(registro)
        if anio is None or anio == anio_en_curso:
            continue
        esperado = esperados.get((registro.get("indicador"), anio))
        if esperado is None:
            continue
        publicado = registro.get("valor")
        if _coincide(publicado, esperado):
            cubiertos.add(registro.get("id"))
        else:
            discrepancias.append(
                {"id": registro.get("id"), "publicado": publicado, "esperado": esperado}
            )
    return ResultadoRecompute(CHECK, cubiertos, discrepancias)
