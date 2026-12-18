import json
import unicodedata
from collections import Counter

import pandas as pd


def key(s):
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.upper().split())


import os

SRC = r"C:\Users\pc\Desktop\Proyectos\Reclamos Municipalidad"

files = ["1790948115_1_AO2023.xlsx", "1790948115_2_AO2024.xlsx",
         "1790948115_3_AO2025.xlsx", "1790948115_4_AO2026.xlsx"]
estado_hoja = {"PENDIENTES": "PENDIENTE", "PENDIENTE": "PENDIENTE",
               "FINALIZADOS": "FINALIZADO", "FINALIZADO": "FINALIZADO"}

tot = pend = fin = anul = otro = 0
por_anio = Counter()
cat = Counter()
dep = Counter()
barrio = Counter()
barrio_cat = {}
anios = {"1790948115_1_AO2023.xlsx": 2023, "1790948115_2_AO2024.xlsx": 2024,
         "1790948115_3_AO2025.xlsx": 2025, "1790948115_4_AO2026.xlsx": 2026}

for f in files:
    sheets = pd.read_excel(os.path.join(SRC, f), sheet_name=None, engine="openpyxl")
    anio = anios[f]
    for hoja, df in sheets.items():
        df = df.dropna(how="all")
        cols = list(df.columns)
        c = {str(x).strip(): x for x in cols}

        def col(*names):
            for n in names:
                if n in c:
                    return c[n]
            return None

        nro = col("Nro Reclamo")
        tipo = col("Tipo de reclamo")
        depc = col("Dependencia", "Dependencia ", "Departamento")
        est = col("Estado")
        bar = col("Barrio")
        for _, row in df.iterrows():
            if pd.isna(row[nro]):
                continue
            tot += 1
            if est is not None and not pd.isna(row[est]):
                e = key(row[est])
            else:
                e = estado_hoja.get(hoja, "?")
            if e == "PENDIENTE":
                pend += 1
            elif e == "FINALIZADO":
                fin += 1
            elif e == "ANULADO":
                anul += 1
            else:
                otro += 1
            por_anio[anio] += 1
            cat[key(row[tipo])] += 1
            dep[key(row[depc])] += 1
            b = key(row[bar]) if (bar is not None and not pd.isna(row[bar])) else None
            if b:
                barrio[b] += 1
                barrio_cat.setdefault(b, Counter())[key(row[tipo])] += 1

print("== RECOMPUTE ==")
print("total", tot)
print("pend", pend, "fin", fin, "anul", anul, "otro", otro)
print("tasa", round(fin / tot * 100, 1))
print("por_anio", dict(sorted(por_anio.items())))
print("top_cat", [(v, k) for k, v in cat.most_common(10)])
print("top_dep", [(v, k) for k, v in dep.most_common(10)])
print("top_barrio", [(v, k) for k, v in barrio.most_common(10)])

# resolucion por anio (finalizados / total)
fin_anio = Counter()
tot_anio = Counter()
for f in files:
    sheets = pd.read_excel(f, sheet_name=None, engine="openpyxl")
    anio = anios[f]
    for hoja, df in sheets.items():
        df = df.dropna(how="all")
        cols = list(df.columns)
        c = {str(x).strip(): x for x in cols}
        nro = c["Nro Reclamo"] if "Nro Reclamo" in c else None
        est = c["Estado"] if "Estado" in c else None
        for _, row in df.iterrows():
            if nro is None or pd.isna(row[nro]):
                continue
            tot_anio[anio] += 1
            e = key(row[est]) if (est is not None and not pd.isna(row[est])) else estado_hoja.get(hoja, "?")
            if e == "FINALIZADO":
                fin_anio[anio] += 1
print("resolucion por anio:")
for a in sorted(tot_anio):
    print("  ", a, round(fin_anio[a] / tot_anio[a] * 100, 1), "%  (fin", fin_anio[a], "/", tot_anio[a], ")")

# comparar con reclamos.json publicado
d = json.load(open("www/datos/reclamos.json", encoding="utf-8"))
print("\n== COMPARACION con reclamos.json ==")
print("json kpis.total", d["kpis"]["total"], "== recompute", tot, "->", "OK" if d["kpis"]["total"] == tot else "MISMATCH")
print("json kpis.finalizados", d["kpis"]["finalizados"], "== recompute", fin)
print("json kpis.tasa", d["kpis"]["tasa_resolucion"], "== recompute", round(fin / tot * 100, 1))
print("json top cat", d["por_categoria"][0]["nombre"], d["por_categoria"][0]["total"], "== recompute", cat.most_common(1)[0][1], cat.most_common(1)[0][0])
print("json top dep", d["por_dependencia"][0]["nombre"], d["por_dependencia"][0]["total"], "== recompute", dep.most_common(1)[0][1], dep.most_common(1)[0][0])
print("json top barrio", d["por_barrio"][0]["nombre"], d["por_barrio"][0]["total"], "== recompute", barrio.most_common(1)[0][1], barrio.most_common(1)[0][0])
