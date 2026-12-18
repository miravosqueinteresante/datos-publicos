"""Chequeos estructurales (N1) de los datos publicados.

Un registro pasa N1 si cumple el schema del documento maestro (§9), usa una
unidad y un estado conocidos, tiene fechas ISO coherentes y no repite ni
superpone datos de un mismo indicador. Los datasets municipales son objetos
agregados (no listas de registros) y pasan por :func:`chequeos_objeto`, que
valida sus sumas internas y la integridad referencial del grafo.

Solo se emiten hallazgos de problemas: una lista vacía significa que todo
está bien.
"""

from collections import defaultdict
from datetime import date

from verification.model import Hallazgo

NIVEL = "N1"
FALLA = "falla"

# Schema del documento maestro §9.
REQUERIDOS = (
    "id",
    "entidad",
    "indicador",
    "valor",
    "unidad",
    "fecha_inicio",
    "fecha_fin",
    "fuente",
    "url",
    "fecha_extraccion",
    "metodo_extraccion",
    "estado_verificacion",
)

UNIDADES = {"GWh", "MWh", "kWh", "MW", "%", "clientes", "G/kWh"}

ESTADOS = {
    "verificado",
    "extraido",
    "revisado",
    "en_conflicto",
    "obsoleto",
    "requiere_revision",
}


def _es_numero(valor):
    """True solo para números reales (``bool`` no cuenta como número)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _fecha(valor):
    """Parsea una fecha ISO; devuelve None si no es válida."""
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def _vacio(registro, campo):
    return campo not in registro or registro[campo] is None or registro[campo] == ""


def _clave_duplicado(registro):
    """Clave que define un registro repetido, o None si no es comparable."""
    valor = registro.get("valor")
    if not _es_numero(valor):
        return None
    return (
        registro.get("indicador"),
        registro.get("fecha_inicio"),
        registro.get("fecha_fin"),
        round(valor, 3),
    )


def chequeos_estructurales(records, *, requeridos=REQUERIDOS, unidades=UNIDADES):
    """Devuelve los hallazgos N1 de ``records`` (lista vacía si todo está bien).

    ``record_id`` identifica el registro donde se reporta el problema. Los
    períodos se consideran intervalos inclusivos y solo se comparan entre
    registros del mismo indicador; un par ya reportado como duplicado no se
    repite como superpuesto.
    """
    hallazgos = []
    ids = defaultdict(int)
    claves = defaultdict(list)
    por_indicador = defaultdict(list)

    for registro in records:
        rid = registro.get("id")
        faltantes = [campo for campo in requeridos if _vacio(registro, campo)]
        for campo in faltantes:
            hallazgos.append(
                Hallazgo("N1-schema", NIVEL, FALLA, f"campo requerido faltante: {campo}", rid)
            )

        valor = registro.get("valor")
        if "valor" not in faltantes and not _es_numero(valor):
            hallazgos.append(
                Hallazgo("N1-valor", NIVEL, FALLA, f"valor no numérico: {valor!r}", rid)
            )

        unidad = registro.get("unidad")
        if "unidad" not in faltantes and unidad not in unidades:
            hallazgos.append(
                Hallazgo("N1-unidad", NIVEL, FALLA, f"unidad desconocida: {unidad!r}", rid)
            )

        estado = registro.get("estado_verificacion")
        if "estado_verificacion" not in faltantes and estado not in ESTADOS:
            hallazgos.append(
                Hallazgo("N1-estado", NIVEL, FALLA, f"estado de verificación desconocido: {estado!r}", rid)
            )

        inicio = _fecha(registro.get("fecha_inicio"))
        fin = _fecha(registro.get("fecha_fin"))
        for campo, fecha in (("fecha_inicio", inicio), ("fecha_fin", fin)):
            if campo not in faltantes and fecha is None:
                hallazgos.append(
                    Hallazgo(
                        "N1-fecha",
                        NIVEL,
                        FALLA,
                        f"{campo} no es una fecha ISO válida: {registro.get(campo)!r}",
                        rid,
                    )
                )
        if "fecha_extraccion" not in faltantes and _fecha(registro.get("fecha_extraccion")) is None:
            hallazgos.append(
                Hallazgo(
                    "N1-fecha",
                    NIVEL,
                    FALLA,
                    f"fecha_extraccion no es una fecha ISO válida: {registro.get('fecha_extraccion')!r}",
                    rid,
                )
            )
        if inicio is not None and fin is not None and inicio > fin:
            hallazgos.append(
                Hallazgo(
                    "N1-periodo",
                    NIVEL,
                    FALLA,
                    f"período inválido: fecha_inicio {inicio} > fecha_fin {fin}",
                    rid,
                )
            )

        if rid is not None:
            ids[rid] += 1

        clave = _clave_duplicado(registro)
        if clave is not None:
            claves[clave].append(rid)

        indicador = registro.get("indicador")
        if indicador and inicio is not None and fin is not None and inicio <= fin:
            por_indicador[indicador].append((inicio, fin, rid, clave))

    for rid, veces in ids.items():
        if veces > 1:
            hallazgos.append(
                Hallazgo("N1-id", NIVEL, FALLA, f"id duplicado: {rid!r} aparece {veces} veces", rid)
            )

    for clave, lista_ids in claves.items():
        if len(lista_ids) > 1:
            hallazgos.append(
                Hallazgo(
                    "N1-duplicado",
                    NIVEL,
                    FALLA,
                    f"registro duplicado {clave}: ids {lista_ids}",
                    lista_ids[1],
                )
            )

    for indicador, items in por_indicador.items():
        for i, (ini_a, fin_a, id_a, clave_a) in enumerate(items):
            for ini_b, fin_b, id_b, clave_b in items[i + 1:]:
                if ini_a > fin_b or ini_b > fin_a:
                    continue
                if clave_a is not None and clave_a == clave_b:
                    continue  # ya reportado como duplicado
                hallazgos.append(
                    Hallazgo(
                        "N1-superposicion",
                        NIVEL,
                        FALLA,
                        f"período superpuesto para indicador {indicador!r}: "
                        f"{id_a!r} [{ini_a}..{fin_a}] y {id_b!r} [{ini_b}..{fin_b}]",
                        id_b,
                    )
                )

    return hallazgos


# ---------------------------------------------------------------------------
# Chequeos de objetos municipales
# ---------------------------------------------------------------------------

# Tolerancias en puntos porcentuales de las tasas publicadas.
TOLERANCIA_TASA_RECLAMOS = 0.1
TOLERANCIA_TASA_EMERGENCIA = 0.2


def _falla(check, detalle, record_id=None):
    """Hallazgo de falla N1 con ``check`` y ``detalle``."""
    return Hallazgo(check, NIVEL, FALLA, detalle, record_id)


def _suma_totales(items):
    """Suma los ``total`` de una lista de objetos, o None si no es sumable.

    Devuelve None si ``items`` no es una lista o si alguna entrada no es un
    objeto con ``total`` numérico: en ese caso el chequeo que la usa reporta
    la estructura incompleta en vez de sumar parcialmente.
    """
    if not isinstance(items, list):
        return None
    total = 0
    for item in items:
        if not isinstance(item, dict) or not _es_numero(item.get("total")):
            return None
        total += item["total"]
    return total


def _chequeos_reclamos(obj):
    """Sumas internas de ``reclamos.json`` (N1).

    ``_meta.registros`` y ``por_estado`` deben sumar ``kpis.total``; los
    estados conocidos no pueden superar el total; la tasa publicada debe
    coincidir con ``finalizados/total*100`` (±0.1); ``por_anio`` debe sumar el
    total y cada año debe cuadrar con sus componentes.
    """
    meta = obj.get("_meta")
    kpis = obj.get("kpis")
    if not isinstance(meta, dict) or not isinstance(kpis, dict):
        return [_falla("N1-reclamos-estructura", "faltan _meta o kpis del objeto")]
    total = kpis.get("total")
    if not _es_numero(total):
        return [_falla("N1-reclamos-total", f"kpis.total no es numérico: {total!r}")]

    hallazgos = []

    registros = meta.get("registros")
    if registros != total:
        hallazgos.append(
            _falla(
                "N1-reclamos-meta",
                f"_meta.registros ({registros!r}) != kpis.total ({total!r})",
            )
        )

    finalizados = kpis.get("finalizados")
    suma_estados = _suma_totales(obj.get("por_estado"))
    if suma_estados is None:
        hallazgos.append(
            _falla("N1-reclamos-estados", "por_estado ausente o con totales no numéricos")
        )
    elif suma_estados != total:
        hallazgos.append(
            _falla(
                "N1-reclamos-estados",
                f"suma de por_estado[].total ({suma_estados}) != kpis.total ({total})",
            )
        )

    partes = [kpis.get("pendientes"), finalizados, kpis.get("anulados")]
    if not all(_es_numero(parte) for parte in partes):
        hallazgos.append(
            _falla(
                "N1-reclamos-kpis",
                "kpis.pendientes/finalizados/anulados deben ser numéricos",
            )
        )
    elif sum(partes) > total:
        hallazgos.append(
            _falla(
                "N1-reclamos-kpis",
                f"pendientes+finalizados+anulados ({sum(partes)}) > total ({total})",
            )
        )

    tasa = kpis.get("tasa_resolucion")
    if not _es_numero(tasa) or not _es_numero(finalizados):
        hallazgos.append(
            _falla(
                "N1-reclamos-tasa",
                "kpis.tasa_resolucion o kpis.finalizados no numéricos",
            )
        )
    else:
        esperada = finalizados / total * 100 if total else 0.0
        if abs(tasa - esperada) > TOLERANCIA_TASA_RECLAMOS:
            hallazgos.append(
                _falla(
                    "N1-reclamos-tasa",
                    f"tasa_resolucion ({tasa}) difiere de "
                    f"finalizados/total*100 ({esperada:.2f}) en más de "
                    f"{TOLERANCIA_TASA_RECLAMOS}",
                )
            )

    por_anio = obj.get("por_anio")
    suma_anios = _suma_totales(por_anio)
    if suma_anios is None:
        hallazgos.append(
            _falla("N1-reclamos-anios", "por_anio ausente o con totales no numéricos")
        )
    else:
        if suma_anios != total:
            hallazgos.append(
                _falla(
                    "N1-reclamos-anios",
                    f"suma de por_anio[].total ({suma_anios}) != kpis.total ({total})",
                )
            )
        for fila in por_anio:
            anio = fila.get("anio")
            componentes = [
                fila.get(campo)
                for campo in ("pendientes", "finalizados", "anulados", "otros")
            ]
            if not all(_es_numero(componente) for componente in componentes):
                hallazgos.append(
                    _falla(
                        "N1-reclamos-anios",
                        f"por_anio {anio!r}: componentes faltantes o no numéricos",
                    )
                )
            elif fila.get("total") != sum(componentes):
                hallazgos.append(
                    _falla(
                        "N1-reclamos-anios",
                        f"por_anio {anio!r}: total ({fila.get('total')!r}) != "
                        f"pendientes+finalizados+anulados+otros "
                        f"({sum(componentes)})",
                    )
                )

    return hallazgos


def _chequeos_arbolado(obj):
    """El total publicado de arbolado debe ser la suma de sus grupos (N1)."""
    total = obj.get("total_registros_arbolado")
    if not _es_numero(total):
        return [
            _falla(
                "N1-arbolado-total",
                f"total_registros_arbolado no es numérico: {total!r}",
            )
        ]
    suma = _suma_totales(obj.get("grupos"))
    if suma is None:
        return [
            _falla("N1-arbolado-grupos", "grupos ausente o con totales no numéricos")
        ]
    if total != suma:
        return [
            _falla(
                "N1-arbolado-total",
                f"total_registros_arbolado ({total}) != suma de grupos[].total ({suma})",
            )
        ]
    return []


def _chequeos_emergencia(obj):
    """Tasas de cierre coherentes con sus conteos en ``emergencia.json`` (N1).

    Solo se contrastan las filas por dependencia y año marcadas ``cubierto``
    con ``tasa`` no nula y denominador distinto de cero: ``tasa`` debe
    coincidir con ``finalizados/(finalizados+pendientes)*100`` (±0.2).
    """
    cierre = obj.get("cierre")
    if not isinstance(cierre, list):
        return [_falla("N1-emergencia-cierre", "cierre ausente o no es una lista")]
    hallazgos = []
    for dependencia in cierre:
        if not isinstance(dependencia, dict):
            hallazgos.append(
                _falla("N1-emergencia-cierre", "una entrada de cierre no es un objeto")
            )
            continue
        nombre = dependencia.get("dependencia")
        por_anio = dependencia.get("por_anio")
        if not isinstance(por_anio, dict):
            hallazgos.append(
                _falla(
                    "N1-emergencia-cierre",
                    f"{nombre!r}: por_anio ausente o no es un objeto",
                )
            )
            continue
        for anio, datos in por_anio.items():
            if not isinstance(datos, dict):
                hallazgos.append(
                    _falla(
                        "N1-emergencia-tasa",
                        f"{nombre!r} {anio}: los datos del año no son un objeto",
                    )
                )
                continue
            tasa = datos.get("tasa")
            if not datos.get("cubierto") or tasa is None:
                continue
            finalizados = datos.get("finalizados")
            pendientes = datos.get("pendientes")
            if not all(_es_numero(valor) for valor in (tasa, finalizados, pendientes)):
                hallazgos.append(
                    _falla(
                        "N1-emergencia-tasa",
                        f"{nombre!r} {anio}: tasa/finalizados/pendientes "
                        "deben ser numéricos",
                    )
                )
                continue
            denominador = finalizados + pendientes
            if denominador == 0:
                continue
            esperada = finalizados / denominador * 100
            if abs(tasa - esperada) > TOLERANCIA_TASA_EMERGENCIA:
                hallazgos.append(
                    _falla(
                        "N1-emergencia-tasa",
                        f"{nombre!r} {anio}: tasa ({tasa}) difiere de "
                        f"finalizados/(finalizados+pendientes)*100 "
                        f"({esperada:.2f}) en más de {TOLERANCIA_TASA_EMERGENCIA}",
                    )
                )
    return hallazgos


def _existe(referencia, conocidos):
    """True si ``referencia`` está en ``conocidos`` (False si no es comparable)."""
    try:
        return referencia in conocidos
    except TypeError:
        return False


def _chequeos_grafo(obj):
    """Integridad referencial de ``grafo.json`` (N1).

    Los ``id`` de ``entidades`` deben ser únicos y toda referencia usada en
    ``relaciones[].origen/destino`` y en ``articulos[].entidades`` debe existir.
    Los valores no comparables (objetos o listas donde se espera un id) se
    reportan como falla en vez de romper el chequeo.
    """
    hallazgos = []

    entidades = obj.get("entidades")
    ids = []
    if not isinstance(entidades, list):
        hallazgos.append(
            _falla("N1-grafo-entidades", "entidades ausente o no es una lista")
        )
    else:
        for i, entidad in enumerate(entidades):
            if not isinstance(entidad, dict):
                hallazgos.append(
                    _falla("N1-grafo-entidades", f"entidades[{i}] no es un objeto")
                )
                continue
            ident = entidad.get("id")
            if ident is None or ident == "":
                hallazgos.append(_falla("N1-grafo-entidades", f"entidades[{i}] sin id"))
                continue
            try:
                hash(ident)
            except TypeError:
                hallazgos.append(
                    _falla(
                        "N1-grafo-entidades",
                        f"entidades[{i}] con id no comparable: {ident!r}",
                    )
                )
                continue
            ids.append(ident)
    vistos = set()
    for ident in ids:
        if ident in vistos:
            hallazgos.append(
                _falla("N1-grafo-entidades", f"id de entidad duplicado: {ident!r}")
            )
        vistos.add(ident)
    conocidos = set(ids)

    relaciones = obj.get("relaciones")
    if not isinstance(relaciones, list):
        hallazgos.append(
            _falla("N1-grafo-relaciones", "relaciones ausente o no es una lista")
        )
    else:
        for i, relacion in enumerate(relaciones):
            if not isinstance(relacion, dict):
                hallazgos.append(
                    _falla("N1-grafo-relaciones", f"relaciones[{i}] no es un objeto")
                )
                continue
            for campo in ("origen", "destino"):
                referencia = relacion.get(campo)
                if not _existe(referencia, conocidos):
                    hallazgos.append(
                        _falla(
                            "N1-grafo-relaciones",
                            f"relaciones[{i}].{campo} referencia una entidad "
                            f"inexistente: {referencia!r}",
                        )
                    )

    articulos = obj.get("articulos")
    if not isinstance(articulos, list):
        hallazgos.append(
            _falla("N1-grafo-articulos", "articulos ausente o no es una lista")
        )
    else:
        for i, articulo in enumerate(articulos):
            if not isinstance(articulo, dict):
                hallazgos.append(
                    _falla("N1-grafo-articulos", f"articulos[{i}] no es un objeto")
                )
                continue
            referencias = articulo.get("entidades")
            if not isinstance(referencias, list):
                hallazgos.append(
                    _falla(
                        "N1-grafo-articulos",
                        f"articulos[{i}].entidades no es una lista",
                    )
                )
                continue
            for referencia in referencias:
                if not _existe(referencia, conocidos):
                    hallazgos.append(
                        _falla(
                            "N1-grafo-articulos",
                            f"articulos[{i}].entidades referencia una entidad "
                            f"inexistente: {referencia!r}",
                        )
                    )

    return hallazgos


# Reglas N1 por nombre de dataset de objeto.
REGLAS_OBJETO = {
    "reclamos": _chequeos_reclamos,
    "arbolado": _chequeos_arbolado,
    "emergencia": _chequeos_emergencia,
    "grafo": _chequeos_grafo,
}


def chequeos_objeto(nombre, obj):
    """Devuelve los hallazgos N1 del objeto agregado ``nombre``.

    Los datasets municipales publican un objeto JSON con secciones (KPIs,
    agrupaciones, grafo) en lugar de una lista de registros; cada uno tiene su
    propia regla de sumas internas o integridad referencial. Un objeto
    desconocido o que no sea un objeto JSON es una falla: no se puede afirmar
    que esté verificado. Una lista vacía significa que todas las sumas
    cuadran.
    """
    if not isinstance(obj, dict):
        return [_falla("N1-objeto", f"el dataset {nombre!r} no es un objeto JSON")]
    regla = REGLAS_OBJETO.get(nombre)
    if regla is None:
        return [_falla("N1-objeto", f"sin reglas de objeto para {nombre!r}")]
    return regla(obj)
