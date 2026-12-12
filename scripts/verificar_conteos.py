#!/usr/bin/env python3
"""Verifica de forma INDEPENDIENTE los conteos publicados en reclamos.json.

Relee los 4 .xlsx originales con una implementación propia (no importa
`consolidar_reclamos.py`) y compara el resultado contra el JSON publicado.
Sale con código 1 si cualquier cifra no coincide.

Uso:
    python scripts/verificar_conteos.py
    python scripts/verificar_conteos.py --json www/datos/reclamos.json
    python scripts/verificar_conteos.py --fuente "C:\\...\\Reclamos Municipalidad"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime

import openpyxl

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_JSON = os.path.join(REPO_DIR, "www", "datos", "reclamos.json")
DEFAULT_SRC = r"C:\Users\pc\Desktop\Proyectos\Reclamos Municipalidad"
FECHA_CORTE = "2026-09-11"

# archivo -> (anio, hojas) con el nombre de hoja tal como viene en el Excel
FILES = {
    "1790948115_1_AO2023.xlsx": (2023, {"PENDIENTES": "PENDIENTE", "FINALIZADOS": "FINALIZADO"}),
    "1790948115_2_AO2024.xlsx": (2024, {"PENDIENTES": "PENDIENTE", "FINALIZADOS": "FINALIZADO"}),
    "1790948115_3_AO2025.xlsx": (2025, {"PENDIENTE": "PENDIENTE", "FINALIZADO": "FINALIZADO"}),
    "1790948115_4_AO2026.xlsx": (2026, {"PENDIENTES": "PENDIENTE", "FINALIZADOS": "FINALIZADO"}),
}


def unaccent(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def norm(s) -> str:
    if s is None:
        return ""
    return " ".join(unaccent(str(s)).split()).upper()


def parse_fecha(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def barrio_2024(s):
    if not s:
        return None
    head = str(s).strip().split(",")[0].strip()
    low = head.lower()
    for prefix in ("bo.", "b.o.", "barrio"):
        if low.startswith(prefix):
            rest = head[len(prefix):].strip()
            return rest or None
    return None


def header_index(hdr, *names):
    """Devuelve el índice de la primera columna que coincida, tolerando espacios."""
    cleaned = [" ".join(str(h).split()) if h is not None else "" for h in hdr]
    for name in names:
        target = " ".join(name.split())
        if target in cleaned:
            return cleaned.index(target)
    return None


def read_records(src: str, problems: list[str], warnings: list[str]):
    records = []
    for fname, (anio, sheets) in FILES.items():
        path = os.path.join(src, fname)
        if not os.path.exists(path):
            problems.append(f"falta el archivo {fname}")
            continue
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for sheet, estado_defecto in sheets.items():
            if sheet not in wb.sheetnames:
                problems.append(f"{fname}: falta la hoja {sheet}")
                continue
            ws = wb[sheet]
            rows = ws.iter_rows(values_only=True)
            hdr = next(rows)
            i_nro = header_index(hdr, "Nro Reclamo")
            i_tipo = header_index(hdr, "Tipo de reclamo")
            i_dep = header_index(hdr, "Dependencia", "Departamento")
            i_fecha = header_index(hdr, "Fecha", "Fecha de derivacion", "Fecha de realización")
            i_estado = header_index(hdr, "Estado")
            i_barrio = header_index(hdr, "Barrio", "Barrio y direccion")
            for r in rows:
                if all(c is None or str(c).strip() == "" for c in r):
                    continue
                nro = r[i_nro] if i_nro is not None and i_nro < len(r) else None
                # El pipeline publicado descarta solo nro=None (celda ausente);
                # una celda vacía (""), en cambio, se conserva. Se replica esa
                # regla y se avisa para que la anomalía quede a la vista.
                if nro is None:
                    continue
                if str(nro).strip() == "":
                    warnings.append(f"{fname} / {sheet}: fila con datos sin Nro Reclamo (se cuenta en el total)")
                estado = r[i_estado] if i_estado is not None and i_estado < len(r) else None
                estado = norm(estado) if estado not in (None, "") else estado_defecto
                tipo = norm(r[i_tipo]) if i_tipo is not None and i_tipo < len(r) else ""
                dep = norm(r[i_dep]) if i_dep is not None and i_dep < len(r) else ""
                fecha = parse_fecha(r[i_fecha]) if i_fecha is not None and i_fecha < len(r) else None
                barrio_raw = r[i_barrio] if i_barrio is not None and i_barrio < len(r) else None
                barrio = norm(barrio_2024(barrio_raw) if anio == 2024 else barrio_raw) or None
                records.append({"anio": anio, "estado": estado, "fecha": fecha,
                                "tipo": tipo, "dep": dep, "barrio": barrio})
        wb.close()
    return records


def build_expected(records):
    por_anio = Counter()
    por_mes = Counter()
    por_estado = Counter()
    por_categoria = Counter()
    por_dependencia = Counter()
    por_barrio = Counter()
    barrio_cat = defaultdict(Counter)
    for r in records:
        a, est = r["anio"], r["estado"]
        por_anio[(a, est)] += 1
        if r["fecha"]:
            por_mes[(r["fecha"][:7], est)] += 1
        por_estado[est] += 1
        if r["tipo"]:
            por_categoria[r["tipo"]] += 1
        if r["dep"]:
            por_dependencia[r["dep"]] += 1
        if r["barrio"] and r["tipo"]:
            barrio_cat[r["barrio"]][r["tipo"]] += 1
        if r["barrio"]:
            por_barrio[r["barrio"]] += 1

    anios = []
    for a in sorted({x for x, _ in por_anio}):
        d = {"anio": a, "pendientes": 0, "finalizados": 0, "anulados": 0, "otros": 0, "total": 0}
        for (aa, est), n in por_anio.items():
            if aa != a:
                continue
            d["total"] += n
            if est == "PENDIENTE":
                d["pendientes"] += n
            elif est == "FINALIZADO":
                d["finalizados"] += n
            elif est == "ANULADO":
                d["anulados"] += n
            else:
                d["otros"] += n
        anios.append(d)

    meses = []
    for m in sorted({x for x, _ in por_mes}):
        d = {"mes": m, "total": 0, "pendientes": 0, "finalizados": 0}
        for (mm, est), n in por_mes.items():
            if mm != m:
                continue
            d["total"] += n
            if est == "PENDIENTE":
                d["pendientes"] += n
            elif est == "FINALIZADO":
                d["finalizados"] += n
        meses.append(d)

    total = len(records)
    fin = sum(1 for r in records if r["estado"] == "FINALIZADO")
    pend = sum(1 for r in records if r["estado"] == "PENDIENTE")

    return {
        "total": total,
        "pendientes": pend,
        "finalizados": fin,
        "anulados": sum(1 for r in records if r["estado"] == "ANULADO"),
        "tasa": round(fin / total * 100, 1) if total else 0.0,
        "por_anio": anios,
        "por_mes": meses,
        "por_estado": [{"estado": k, "total": v}
                       for k, v in sorted(por_estado.items(), key=lambda x: -x[1])],
        "por_categoria": [{"nombre": k, "total": v}
                          for k, v in sorted(por_categoria.items(), key=lambda x: (-x[1], x[0]))],
        "por_dependencia": [{"nombre": k, "total": v}
                            for k, v in sorted(por_dependencia.items(), key=lambda x: (-x[1], x[0]))],
        "por_barrio": [{"nombre": k, "total": v}
                       for k, v in sorted(por_barrio.items(), key=lambda x: (-x[1], x[0]))
                       if v >= 5],
        "por_barrio_categoria": sorted(
            [{"barrio": b,
              "total": sum(c.values()),
              "top": [{"nombre": k, "total": v}
                      for k, v in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:5]]}
             for b, c in barrio_cat.items() if sum(c.values()) >= 5],
            key=lambda x: (-x["total"], x["barrio"])),
        "fechas": sorted(r["fecha"] for r in records if r["fecha"]),
        "sin_fecha": sum(1 for r in records if not r["fecha"]),
    }


def compare(expected, published, failures: list[str]):
    def check(name, got, want):
        if got != want:
            failures.append(f"{name}: publicado={want!r} recalculado={got!r}")

    kpis = published.get("kpis", {})
    check("kpis.total", expected["total"], kpis.get("total"))
    check("kpis.pendientes", expected["pendientes"], kpis.get("pendientes"))
    check("kpis.finalizados", expected["finalizados"], kpis.get("finalizados"))
    check("kpis.anulados", expected["anulados"], kpis.get("anulados"))
    check("kpis.tasa_resolucion", expected["tasa"], kpis.get("tasa_resolucion"))
    check("_meta.registros", expected["total"], published.get("_meta", {}).get("registros"))

    for key in ("por_anio", "por_mes", "por_estado", "por_categoria",
                "por_dependencia", "por_barrio", "por_barrio_categoria"):
        check(key, expected[key], published.get(key))

    cat = expected["por_categoria"][0] if expected["por_categoria"] else {"nombre": "", "total": 0}
    dep = expected["por_dependencia"][0] if expected["por_dependencia"] else {"nombre": "", "total": 0}
    check("kpis.categoria_top", cat["nombre"], kpis.get("categoria_top"))
    check("kpis.categoria_top_total", cat["total"], kpis.get("categoria_top_total"))
    check("kpis.dependencia_top", dep["nombre"], kpis.get("dependencia_top"))
    check("kpis.dependencia_top_total", dep["total"], kpis.get("dependencia_top_total"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", default=DEFAULT_JSON, help="JSON publicado a verificar")
    ap.add_argument("--fuente", default=DEFAULT_SRC, help="Carpeta con los .xlsx fuente")
    args = ap.parse_args()

    problems: list[str] = []
    warnings: list[str] = []
    records = read_records(args.fuente, problems, warnings)
    if problems:
        for p in problems:
            print(f"ERROR: {p}", file=sys.stderr)
        return 1

    expected = build_expected(records)
    with open(args.json, encoding="utf-8") as fh:
        published = json.load(fh)

    failures: list[str] = []
    compare(expected, published, failures)

    print("== CONTEO RECALCULADO ==")
    print(f"registros      {expected['total']}")
    print(f"pendientes     {expected['pendientes']}")
    print(f"finalizados    {expected['finalizados']}")
    print(f"anulados       {expected['anulados']}")
    print(f"tasa           {expected['tasa']} %")
    for a in expected["por_anio"]:
        print(f"  {a['anio']}  total={a['total']:5d}  pend={a['pendientes']:5d}  "
              f"fin={a['finalizados']:5d}  anul={a['anulados']:4d}  otros={a['otros']:3d}")

    print("\n== CONTROL DE FECHAS ==")
    fechas = expected["fechas"]
    if fechas:
        print(f"mínima {fechas[0]}   máxima {fechas[-1]}   sin fecha {expected['sin_fecha']}")
        if fechas[-1] > FECHA_CORTE:
            failures.append(f"hay registros posteriores al corte {FECHA_CORTE}: {fechas[-1]}")
    else:
        failures.append("no se pudo leer ninguna fecha")

    print("\n== RESULTADO ==")
    for w in warnings:
        print(f"AVISO: {w}")
    if failures:
        for f in failures:
            print(f"FALLA: {f}", file=sys.stderr)
        print(f"{len(failures)} discrepancia(s).", file=sys.stderr)
        return 1
    print("OK: el JSON publicado coincide con los 4 Excel y no hay fechas posteriores al corte.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
