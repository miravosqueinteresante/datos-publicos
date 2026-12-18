"""Asignación de ``estado_verificacion`` por registro a partir de la evidencia.

Cada registro recibe el estado más alto que justifique la evidencia reunida:
``requiere_revision`` (falla N1/N2) > ``en_conflicto`` (discrepancia N3) >
``verificado`` (cubierto por N3) > ``revisado`` (extracción manual) >
``extraido``. Los hallazgos de nivel N4 y los recálculos no ejecutados nunca
cambian el estado.
"""

from verification.model import Hallazgo, ResultadoRecompute

REQUIERE_REVISION = "requiere_revision"
EN_CONFLICTO = "en_conflicto"
VERIFICADO = "verificado"
REVISADO = "revisado"
EXTRAIDO = "extraido"

# Solo las fallas de estructura e invariantes bloquean un registro.
NIVELES_BLOQUEANTES = {"N1", "N2"}
FALLA = "falla"
METODO_MANUAL = "extraccion_manual"


def asignar_estados(
    records: list[dict],
    hallazgos: list[Hallazgo],
    recomputes: list[ResultadoRecompute],
) -> tuple[list[dict], dict[str, list[str]]]:
    """Devuelve copias de ``records`` con ``estado_verificacion`` y los motivos.

    ``motivos`` indexa por ``id`` las razones de ``requiere_revision`` o
    ``en_conflicto``. La lista de entrada no se muta: cada registro de salida
    es un diccionario nuevo.
    """
    fallas: dict[str, list[str]] = {}
    for hallazgo in hallazgos:
        if (
            hallazgo.record_id is not None
            and hallazgo.nivel in NIVELES_BLOQUEANTES
            and hallazgo.resultado == FALLA
        ):
            fallas.setdefault(hallazgo.record_id, []).append(hallazgo.detalle)

    cubiertos: set[str] = set()
    conflictos: dict[str, list[str]] = {}
    for recompute in recomputes:
        if recompute.no_ejecutado is not None:
            continue  # sin recálculo no hay ascenso ni conflicto
        cubiertos.update(recompute.cubiertos)
        for discrepancia in recompute.discrepancias:
            rid = discrepancia.get("id")
            if rid is None:
                continue
            conflictos.setdefault(rid, []).append(
                f"{recompute.check}: publicado {discrepancia.get('publicado')!r} "
                f"!= esperado {discrepancia.get('esperado')!r}"
            )

    salida = []
    motivos: dict[str, list[str]] = {}
    for registro in records:
        copia = dict(registro)
        rid = copia.get("id")
        if rid in fallas:
            copia["estado_verificacion"] = REQUIERE_REVISION
            motivos[rid] = list(fallas[rid])
        elif rid in conflictos:
            copia["estado_verificacion"] = EN_CONFLICTO
            motivos[rid] = list(conflictos[rid])
        elif rid in cubiertos:
            copia["estado_verificacion"] = VERIFICADO
        elif copia.get("metodo_extraccion") == METODO_MANUAL:
            copia["estado_verificacion"] = REVISADO
        else:
            copia["estado_verificacion"] = EXTRAIDO
        salida.append(copia)

    return salida, motivos
