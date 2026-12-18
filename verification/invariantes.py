"""Invariantes independientes (N2) entre registros de una misma fuente.

N2 no vuelve a la fuente original: contrasta registros publicados entre sí
buscando incoherencias aritméticas que deberían cumplirse siempre. Las reglas
se agrupan por año y solo se evalúan cuando el grupo está completo, para no
fabricar fallas por datos que la fuente todavía no publicó.

Reglas implementadas:

- ANDE, pérdidas: ``distribución + transmisión ≈ total`` (tolerancia 0.05
  puntos porcentuales).
- ANDE, clientes: ``suma de categorías ≈ total`` (tolerancia 1 cliente).
- ANDE, consumo: ``ratio = (consumo_total - suma_categorías) / consumo_total``
  debe coincidir con ``perdidas_totales / 100`` dentro de ±0.02. ``consumo_total``
  del SIN incluye las pérdidas, mientras que la suma por categoría es energía
  facturada (BAGP, p. 15); por eso la diferencia relativa equivale al
  porcentaje de pérdidas.
- Itaipú: ``generación 50 Hz + 60 Hz ≈ generación total`` y
  ``suministro Paraguay + Brasil ≈ generación total`` (error relativo ≤ 0.005).
- Yacyretá: ``suministro Argentina + Paraguay ≈ generación total`` (error
  relativo ≤ 0.005).

Cuando un grupo falla se emite un ``Hallazgo`` por **cada** registro
involucrado, con su ``record_id``, para que la revisión pueda corregir
cualquiera de los valores en conflicto. Solo se emiten hallazgos de problemas:
una lista vacía significa que todo está bien.
"""

from collections import defaultdict

from verification.model import Hallazgo

NIVEL = "N2"
FALLA = "falla"

# Tolerancias de cada regla.
TOLERANCIA_PERDIDAS = 0.05
TOLERANCIA_CLIENTES = 1.0
TOLERANCIA_RATIO_CONSUMO = 0.02
TOLERANCIA_RELATIVA = 0.005


def _es_numero(valor):
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _anio(registro):
    """Año de un registro según sus fechas ISO, o None si no se puede saber."""
    for campo in ("fecha_inicio", "fecha_fin"):
        valor = registro.get(campo)
        if isinstance(valor, str) and len(valor) >= 4 and valor[:4].isdigit():
            return valor[:4]
    return None


def _clave_periodo(registro):
    """Ordena registros del mismo indicador para quedarse con el más reciente."""
    return (registro.get("fecha_fin") or "", registro.get("fecha_inicio") or "")


def _por_anio(records):
    """Agrupa los registros por año; los que no tienen fecha van a None."""
    grupos = defaultdict(list)
    for registro in records:
        grupos[_anio(registro)].append(registro)
    return grupos


def _elegir(grupo):
    """Un registro por indicador: el más reciente del año, si su valor es numérico.

    En los datos reales de ANDE las pérdidas son de diciembre y el consumo
    anual; comparar ambos dentro del mismo año y quedarse con el último
    registro de pérdidas evita que un período distinto las deje fuera.
    """
    elegidos = {}
    for registro in grupo:
        indicador = registro.get("indicador")
        valor = registro.get("valor")
        if not indicador or not _es_numero(valor):
            continue
        anterior = elegidos.get(indicador)
        if anterior is None or _clave_periodo(registro) >= _clave_periodo(anterior):
            elegidos[indicador] = registro
    return elegidos


def _hallazgos(check, detalle, registros):
    """Un hallazgo de falla por cada registro involucrado en el grupo."""
    return [
        Hallazgo(check, NIVEL, FALLA, detalle, registro.get("id"))
        for registro in registros
    ]


def _con_tolerancia(check, anio, calculado, esperado, registros, tolerancia, descripcion):
    """Compara dos valores y, si se alejan más que la tolerancia, marca el grupo."""
    if abs(calculado - esperado) <= tolerancia:
        return []
    detalle = (
        f"{anio}: {descripcion}: se obtuvo {calculado:.6g} y se esperaba "
        f"{esperado:.6g} (tolerancia {tolerancia:g})"
    )
    return _hallazgos(check, detalle, registros)


def _perdidas(anio, elegidos):
    """ANDE: la suma de pérdidas por etapa debe dar el total publicado."""
    nombres = ("perdidas_distribucion", "perdidas_transmision", "perdidas_totales")
    if not all(nombre in elegidos for nombre in nombres):
        return []
    registros = [elegidos[nombre] for nombre in nombres]
    distribucion, transmision, total = (registro["valor"] for registro in registros)
    return _con_tolerancia(
        "N2-perdidas",
        anio,
        distribucion + transmision,
        total,
        registros,
        TOLERANCIA_PERDIDAS,
        "pérdidas distribución + transmisión vs total",
    )


def _clientes(anio, elegidos):
    """ANDE: la suma de clientes por categoría debe dar el total publicado."""
    total = elegidos.get("clientes_total")
    categorias = [
        registro
        for indicador, registro in elegidos.items()
        if indicador.startswith("clientes_categoria_")
    ]
    if total is None or not categorias:
        return []
    suma = sum(registro["valor"] for registro in categorias)
    return _con_tolerancia(
        "N2-clientes",
        anio,
        suma,
        total["valor"],
        [total, *categorias],
        TOLERANCIA_CLIENTES,
        "suma de clientes por categoría vs total",
    )


def _consumo(anio, elegidos):
    """ANDE: la energía no facturada debe explicarse por las pérdidas totales.

    ``consumo_total`` del SIN incluye las pérdidas y la suma por categoría es
    energía facturada (BAGP, p. 15), así que ``(total - suma) / total`` es la
    fracción perdida y debe coincidir con ``perdidas_totales / 100``.
    """
    total = elegidos.get("consumo_total")
    perdidas = elegidos.get("perdidas_totales")
    categorias = [registro for indicador, registro in elegidos.items() if indicador.startswith("consumo_categoria_")]
    if total is None or perdidas is None or not categorias:
        return []
    if total["valor"] == 0:
        return []
    suma = sum(registro["valor"] for registro in categorias)
    ratio = (total["valor"] - suma) / total["valor"]
    return _con_tolerancia(
        "N2-consumo",
        anio,
        ratio,
        perdidas["valor"] / 100,
        [total, perdidas, *categorias],
        TOLERANCIA_RATIO_CONSUMO,
        "fracción no facturada vs pérdidas totales",
    )


def _suma_vs_total(anio, elegidos, check, total_nombre, partes, descripcion):
    """Comprueba ``total ≈ suma(partes)`` con error relativo acotado."""
    total = elegidos.get(total_nombre)
    registros_partes = [elegidos[parte] for parte in partes if parte in elegidos]
    if total is None or len(registros_partes) != len(partes) or total["valor"] == 0:
        return []
    suma = sum(registro["valor"] for registro in registros_partes)
    error_relativo = abs(suma - total["valor"]) / abs(total["valor"])
    if error_relativo <= TOLERANCIA_RELATIVA:
        return []
    detalle = (
        f"{anio}: {descripcion}: suma {suma:.6g} vs total {total['valor']:.6g} "
        f"(error relativo {error_relativo:.4g} > {TOLERANCIA_RELATIVA:g})"
    )
    return _hallazgos(check, detalle, [total, *registros_partes])


def _itaipu(anio, elegidos):
    """Itaipú: sectores de generación y entrega a ambos mercados."""
    hallazgos = _suma_vs_total(
        anio,
        elegidos,
        "N2-generacion",
        "generacion_total",
        ["generacion_sector_50hz", "generacion_sector_60hz"],
        "generación por sector (50 Hz + 60 Hz) vs total",
    )
    hallazgos += _suma_vs_total(
        anio,
        elegidos,
        "N2-suministro",
        "generacion_total",
        ["suministro_paraguay", "suministro_brasil"],
        "suministro Paraguay + Brasil vs generación total",
    )
    return hallazgos


def _yacyreta(anio, elegidos):
    """Yacyretá: la generación total se reparte entre Argentina y Paraguay."""
    return _suma_vs_total(
        anio,
        elegidos,
        "N2-suministro",
        "generacion_total",
        ["suministro_argentina", "suministro_paraguay"],
        "suministro Argentina + Paraguay vs generación total",
    )


# Reglas por fuente. Una fuente sin reglas conocidas no produce hallazgos.
_REGLAS = {
    "ande": (_perdidas, _clientes, _consumo),
    "itaipu": (_itaipu,),
    "yacyreta": (_yacyreta,),
}


def invariantes(nombre: str, records: list[dict]) -> list[Hallazgo]:
    """Evalúa los invariantes N2 de la fuente ``nombre`` sobre ``records``.

    Devuelve una lista de ``Hallazgo`` (vacía si todo es coherente). Cada regla
    se evalúa por año y solo cuando están presentes todos los registros que
    necesita; una fuente sin reglas conocidas devuelve una lista vacía.
    """
    reglas = _REGLAS.get(nombre)
    if reglas is None:
        return []
    hallazgos = []
    for anio, grupo in _por_anio(records).items():
        elegidos = _elegir(grupo)
        for regla in reglas:
            hallazgos.extend(regla(anio, elegidos))
    return hallazgos
