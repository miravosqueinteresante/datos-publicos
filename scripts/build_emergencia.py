#!/usr/bin/env python3
"""Artefacto de rendición de cuentas para la página de la emergencia 2026.

Calcula dos cosas que el dataset de reclamos permite medir y que no estaban
publicadas:

  * espera: cuánto lleva abierto lo pendiente al corte (11/09/2026);
  * cierre: qué proporción de los registros de cada dependencia y año figura
    como finalizada, y si esa dependencia aparece o no en el listado de
    finalizados (hay años en que el export no la incluye).

Salida: www/datos/emergencia.json

Uso:
    python scripts/build_emergencia.py --fuente "C:\\...\\Reclamos Municipalidad"
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime

import openpyxl

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(REPO_DIR, "www", "datos", "emergencia.json")

CORTE = date(2026, 9, 11)
CORTE_TXT = "11/09/2026"
ANIOS = (2023, 2024, 2025, 2026)

FILES = [
    ("1790948115_1_AO2023.xlsx", 2023, ["PENDIENTES", "FINALIZADOS"]),
    ("1790948115_2_AO2024.xlsx", 2024, ["PENDIENTES", "FINALIZADOS"]),
    ("1790948115_3_AO2025.xlsx", 2025, ["PENDIENTE", "FINALIZADO"]),
    ("1790948115_4_AO2026.xlsx", 2026, ["PENDIENTES", "FINALIZADOS"]),
]

SERVICIO = {
    "PODA DE ARBOLES EN LA VIA PUBLICA",
    "DESTRONQUE DE ARBOLES",
}
ARBOLADO = SERVICIO | {
    "AUTORIZACION PARA PODA (POR CUENTA PROPIA)",
    "AUTORIZACION DE DESTRONQUE POR CUENTA PROPIA",
    "PODA INTERIOR - NOTIFICAR",
    "PODA Y/O DESTRONQUE ILEGAL",
    "INTERVENCION ENTRE VECINOS/ PODA O DESTRONQUE",
    "EVALUACION FITOSANITARIA",
    "RETIRO DE RAMAS",
    "ARBOL CAIDO",
}

# Etiquetas publicables. El resto se arma a partir del nombre normalizado.
ETIQUETAS_DEP = {
    "DIRECCION GENERAL DE GESTION AMBIENTAL": "Gestión Ambiental",
    "DIRECCION DE LA POLICIA MUNICIPAL DE VIGILANCIA": "Policía Municipal de Vigilancia",
    "DIRECCION DE VIALIDAD": "Dirección de Vialidad",
    "POLICIA MUNICIPAL DE TRANSITO": "Policía Municipal de Tránsito",
    "DIRECCION DE OBRAS PARTICULARES - DEPARTAMENTO DE FISCALIZACION DE OBRAS PARTICULARES":
        "Obras Particulares",
    "UNIDAD DE DENUNCIAS Y RECLAMOS": "Unidad de Denuncias y Reclamos",
    "DIRECCION GENERAL DE DESARROLLO URBANO": "Desarrollo Urbano",
    "DIRECCION DE SERVICIOS URBANOS": "Servicios Urbanos",
}

DEPS_PUBLICADAS = 5


def norm(value) -> str:
    if value is None:
        return ""
    s = unicodedata.normalize("NFD", str(value))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.split()).upper()


def parse_fecha(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def etiqueta_dep(nombre: str) -> str:
    if nombre in ETIQUETAS_DEP:
        return ETIQUETAS_DEP[nombre]
    return nombre.title()


def load_records(src: str) -> list[dict]:
    """Lee los cuatro Excel y devuelve registros con el estado efectivo.

    El estado sale de la columna `Estado` cuando existe; si la hoja no la trae
    (2023), usa el estado por defecto de la hoja. Esto evita contar como
    pendientes las 58 filas ANULADO/PRUEBA que viven en hojas de pendientes.
    """
    records: list[dict] = []
    for fname, anio, sheets in FILES:
        path = os.path.join(src, fname)
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for sheet in sheets:
            defecto = "PENDIENTE" if "PEND" in sheet else "FINALIZADO"
            ws = wb[sheet]
            rows = ws.iter_rows(values_only=True)
            hdr = [" ".join(str(h).split()) if h is not None else "" for h in next(rows)]
            idx = {h: i for i, h in enumerate(hdr)}
            i_estado = idx.get("Estado")
            i_tipo = idx.get("Tipo de reclamo")
            i_dep = idx.get("Dependencia") or idx.get("Departamento")
            i_fecha = next((idx[h] for h in ("Fecha", "Fecha de derivacion",
                                             "Fecha de derivación", "Fecha de realización")
                            if h in idx), None)
            i_barrio = idx.get("Barrio") or idx.get("Barrio y direccion")
            for r in rows:
                if all(c is None or str(c).strip() == "" for c in r):
                    continue
                estado = r[i_estado] if i_estado is not None and i_estado < len(r) else None
                estado = norm(estado) if estado not in (None, "") else defecto
                records.append({
                    "anio": anio,
                    "estado": estado,
                    "tipo": norm(r[i_tipo]) if i_tipo is not None and i_tipo < len(r) else "",
                    "dep": norm(r[i_dep]) if i_dep is not None and i_dep < len(r) else "",
                    "barrio": norm(r[i_barrio]) if i_barrio is not None and i_barrio < len(r) else "",
                    "fecha": parse_fecha(r[i_fecha]) if i_fecha is not None and i_fecha < len(r) else None,
                })
        wb.close()
    return records


def _stats(sub: list[dict]) -> dict:
    esperas = sorted((CORTE - r["fecha"]).days for r in sub if r["fecha"])
    n = len(esperas)
    if not n:
        return {"n": 0, "mediana": None, "p90": None,
                "cubos": {"lt90": 0, "d90_364": 0, "d365_729": 0, "gte730": 0}}
    return {
        "n": n,
        "mediana": round(statistics.median(esperas), 1),
        "p90": esperas[max(0, math.ceil(0.9 * n) - 1)],
        "cubos": {
            "lt90": sum(1 for d in esperas if d < 90),
            "d90_364": sum(1 for d in esperas if 90 <= d < 365),
            "d365_729": sum(1 for d in esperas if 365 <= d < 730),
            "gte730": sum(1 for d in esperas if d >= 730),
        },
    }


def build_espera(records: list[dict]) -> dict:
    pendientes = [r for r in records if r["estado"] == "PENDIENTE"]
    return {
        "global": _stats(pendientes),
        "arbolado": _stats([r for r in pendientes if r["tipo"] in ARBOLADO]),
        "servicio": _stats([r for r in pendientes if r["tipo"] in SERVICIO]),
    }


def _dependencias_top(records: list[dict], limite: int = DEPS_PUBLICADAS) -> list[str]:
    c = Counter(r["dep"] for r in records if r["dep"])
    return [d for d, _ in c.most_common(limite)]


def build_cierre(records: list[dict], deps: list[str]) -> list[dict]:
    salida = []
    for dep in deps:
        por_anio = {}
        for anio in ANIOS:
            fin = sum(1 for r in records
                      if r["dep"] == dep and r["anio"] == anio and r["estado"] == "FINALIZADO")
            pend = sum(1 for r in records
                       if r["dep"] == dep and r["anio"] == anio and r["estado"] == "PENDIENTE")
            total = fin + pend
            cubierto = fin > 0
            por_anio[str(anio)] = {
                # Sin filas finalizadas no hay medición: la tasa es null y la
                # página muestra «sin datos». Nunca un 0 que parezca desempeño.
                "tasa": round(fin / total * 100, 1) if total and cubierto else None,
                "finalizados": fin,
                "pendientes": pend,
                "cubierto": cubierto,
            }
        salida.append({
            "dependencia": dep,
            "etiqueta": etiqueta_dep(dep),
            "por_anio": por_anio,
        })
    return salida


def build_cobertura(records: list[dict]) -> dict:
    salida = {}
    for anio in ANIOS:
        pend = {r["dep"] for r in records
                if r["anio"] == anio and r["estado"] == "PENDIENTE" and r["dep"]}
        fin = {r["dep"] for r in records
               if r["anio"] == anio and r["estado"] == "FINALIZADO" and r["dep"]}
        salida[str(anio)] = {"cubiertas": len(fin), "totales": len(pend)}
    return salida


def build_barrios(records: list[dict]) -> dict:
    """Cobertura territorial. Solo 2025 y 2026 traen barrio utilizable.

    2023 no registra barrio; 2024 mezcla barrio con dirección en un solo campo.
    """
    salida = {}
    for anio in (2025, 2026):
        con_barrio = {r["barrio"] for r in records if r["anio"] == anio and r["barrio"]}
        con_arbolado = {r["barrio"] for r in records
                        if r["anio"] == anio and r["barrio"] and r["tipo"] in ARBOLADO}
        salida[str(anio)] = {
            "con_arbolado": len(con_arbolado),
            "total": len(con_barrio),
        }
    return salida


def build(src: str) -> dict:
    records = load_records(src)
    deps = _dependencias_top(records)
    return {
        "_meta": {
            "titulo": "Espera y cierre de reclamos por dependencia",
            "fuente": "Departamento de Atención al Ciudadano, Municipalidad de Asunción",
            "pedido": "106387",
            "fecha_corte": CORTE_TXT,
            "generado": datetime.utcnow().strftime("%Y-%m-%d"),
            "nota": (
                "Espera medida desde la fecha registrada en el archivo "
                "(derivación en 2023–2024, alta en 2025–2026), no desde la "
                "presentación del vecino. La tasa de cierre no distingue entre "
                "«no cerró» y «no informó el cierre al DAC»."
            ),
        },
        "espera": build_espera(records),
        "cierre": build_cierre(records, deps),
        "cobertura_finalizados": build_cobertura(records),
        "barrios": build_barrios(records),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuente", required=True,
                        help="carpeta con los cuatro Excel del DAC")
    args = parser.parse_args(argv)

    payload = build(args.fuente)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print("OK: %s (%d pendientes con fecha)" % (OUT_PATH, payload["espera"]["global"]["n"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
