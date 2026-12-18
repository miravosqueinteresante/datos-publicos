"""Chequeos estructurales (N1) de los registros publicados.

Un registro pasa N1 si cumple el schema del documento maestro (§9), usa una
unidad y un estado conocidos, tiene fechas ISO coherentes y no repite ni
superpone datos de un mismo indicador.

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
