# Plan: Conector Itaipú Binacional (ONS API)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Estado:** Completado (2026-12-17) · implementado en `connectors/itaipu/` y en producción

**Goal:** Crear un conector independiente para Itaipú que consuma datos horarios del ONS de Brasil y genere indicadores estructurados con trazabilidad completa.

**Architecture:** Conector tipo ANDE con extractor CSV del ONS. Descarga `GERACAO_ITAIPU.csv` (14.8 MB, 26+ años, base horaria), extrae indicadores clave (generación total, sector 50Hz, suministro a Paraguay), agrega a base anual y genera registros con el mismo schema que ANDE.

**Tech Stack:** Python 3.10+, csv stdlib, urllib (sin dependencias externas)

---

## Fuente de datos

- **URL CSV:** `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/GERACAO_ITAIPU.csv`
- **Formato:** CSV delimitado por `;`, decimal `.`, encoding UTF-8
- **Columnas:** `din_instante;val_itaipu_total;val_itaipu_60hz;val_itaipu_50hz;val_itaipu_50hz_br;val_itaipu_br`
- **Cobertura:** 2000-01-01 hasta hoy (actualización diaria)
- **Auth:** Ninguna

## Indicadores a generar

| Indicador | Descripción | Columna ONS | Unidad |
|-----------|-------------|-------------|--------|
| `generacion_total` | Generación total Itaipú | `val_itaipu_total` | GWh |
| `generacion_sector_60hz` | Sector Brasil (60 Hz) | `val_itaipu_60hz` | GWh |
| `generacion_sector_50hz` | Sector Paraguay (50 Hz) | `val_itaipu_50hz` | GWh |
| `suministro_brasil` | Total suministrado a Brasil | `val_itaipu_br` | GWh |
| `suministro_paraguay` | Total suministrado a Paraguay | `val_itaipu_50hz - val_itaipu_50hz_br` | GWh |

## Archivos a crear

| Archivo | Responsabilidad |
|---------|----------------|
| `connectors/itaipu/__init__.py` | Package marker (vacío) |
| `connectors/itaipu/connector.py` | Lógica principal: fetch, extract, normalize, store |
| `connectors/itaipu/extractor.py` | Parsing CSV del ONS |
| `connectors/itaipu/normalizer.py` | Conversión MW→GWh, agregación anual |
| `connectors/itaipu/metadata.py` | Construcción de records (reutiliza schema ANDE) |
| `connectors/itaipu/run.py` | Entry point |
| `connectors/itaipu/tests/__init__.py` | Package marker |
| `connectors/itaipu/tests/test_extractor.py` | Tests del extractor |
| `connectors/itaipu/tests/test_connector.py` | Tests del conector completo |

---

### Task 1: Crear estructura del paquete

**Files:**
- Create: `connectors/itaipu/__init__.py`
- Create: `connectors/itaipu/tests/__init__.py`

- [x] **Step 1: Crear directorios y __init__.py**

```bash
mkdir -p connectors/itaipu/tests
touch connectors/itaipu/__init__.py
touch connectors/itaipu/tests/__init__.py
```

- [x] **Step 2: Commit**

```bash
git add connectors/itaipu/
git commit -m "feat(itaipu): crear estructura del paquete conector"
```

---

### Task 2: Crear extractor CSV

**Files:**
- Create: `connectors/itaipu/extractor.py`
- Create: `connectors/itaipu/tests/test_extractor.py`

- [x] **Step 1: Write the failing test**

Create `connectors/itaipu/tests/test_extractor.py`:

```python
import os
import unittest
from .. import extractor

FIXTURE = os.path.join(os.path.dirname(__file__), "..", "fixtures", "itaipu_sample.csv")


class TestExtractor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FIXTURE, encoding="utf-8") as f:
            cls.rows = extractor.parse_csv(f.read())

    def test_parse_returns_list(self):
        self.assertIsInstance(self.rows, list)

    def test_parse_extracts_rows(self):
        self.assertGreater(len(self.rows), 0)

    def test_row_has_required_fields(self):
        row = self.rows[0]
        for field in ("din_instante", "val_itaipu_total", "val_itaipu_50hz"):
            self.assertIn(field, row)

    def test_values_are_floats(self):
        row = self.rows[0]
        self.assertIsInstance(row["val_itaipu_total"], float)

    def test_date_parsed(self):
        row = self.rows[0]
        self.assertEqual(row["din_instante"].year, 2024)


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Create fixture file**

Create `connectors/itaipu/fixtures/itaipu_sample.csv`:

```
din_instante;val_itaipu_total;val_itaipu_60hz;val_itaipu_50hz;val_itaipu_50hz_br;val_itaipu_br
2024-01-01 00:00:00;7500.0;2100.0;5400.0;4400.0;6500.0
2024-01-01 01:00:00;7200.0;2000.0;5200.0;4200.0;6200.0
2024-06-15 12:00:00;8100.0;2300.0;5800.0;4700.0;7000.0
2024-12-31 23:00:00;6900.0;1900.0;5000.0;4000.0;5900.0
```

- [x] **Step 3: Run test to verify it fails**

Run: `python -m unittest connectors.itaipu.tests.test_extractor`
Expected: FAIL with ImportError

- [x] **Step 4: Write minimal implementation**

Create `connectors/itaipu/extractor.py`:

```python
import csv
import io
from datetime import datetime


def parse_csv(text):
    """Parse CSV del ONS con delimitador ';'."""
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    rows = []
    for row in reader:
        rows.append({
            "din_instante": datetime.fromisoformat(row["din_instante"]),
            "val_itaipu_total": float(row["val_itaipu_total"]),
            "val_itaipu_60hz": float(row["val_itaipu_60hz"]),
            "val_itaipu_50hz": float(row["val_itaipu_50hz"]),
            "val_itaipu_50hz_br": float(row["val_itaipu_50hz_br"]),
            "val_itaipu_br": float(row["val_itaipu_br"]),
        })
    return rows
```

- [x] **Step 5: Run test to verify it passes**

Run: `python -m unittest connectors.itaipu.tests.test_extractor`
Expected: OK (5 tests)

- [x] **Step 6: Commit**

```bash
git add connectors/itaipu/extractor.py connectors/itaipu/tests/test_extractor.py connectors/itaipu/fixtures/
git commit -m "feat(itaipu): extractor CSV del ONS con tests"
```

---

### Task 3: Crear normalizador

**Files:**
- Create: `connectors/itaipu/normalizer.py`

- [x] **Step 1: Create normalizer**

Create `connectors/itaipu/normalizer.py`:

```python
from collections import defaultdict


def aggregate_yearly(rows):
    """Agrega datos horarios a base anual (suma MW → GWh)."""
    by_year = defaultdict(lambda: {
        "total": 0.0, "60hz": 0.0, "50hz": 0.0, "br": 0.0, "count": 0
    })
    for row in rows:
        year = row["din_instante"].year
        by_year[year]["total"] += row["val_itaipu_total"]
        by_year[year]["60hz"] += row["val_itaipu_60hz"]
        by_year[year]["50hz"] += row["val_itaipu_50hz"]
        by_year[year]["br"] += row["val_itaipu_br"]
        by_year[year]["count"] += 1
    result = []
    for year in sorted(by_year):
        d = by_year[year]
        result.append({
            "year": year,
            "generacion_total_mw": d["total"],
            "generacion_60hz_mw": d["60hz"],
            "generacion_50hz_mw": d["50hz"],
            "suministro_brasil_mw": d["br"],
            "suministro_paraguay_mw": d["50hz"] - d["br"],
            "horas": d["count"],
        })
    return result


def mw_to_gwh(mw_hours):
    """Convierte MW·horas a GWh."""
    return mw_hours / 1000.0
```

- [x] **Step 2: Commit**

```bash
git add connectors/itaipu/normalizer.py
git commit -m "feat(itaipu): normalizador con agregación anual y conversión MW→GWh"
```

---

### Task 4: Crear metadata y connector

**Files:**
- Create: `connectors/itaipu/metadata.py`
- Create: `connectors/itaipu/connector.py`

- [x] **Step 1: Create metadata**

Create `connectors/itaipu/metadata.py`:

```python
from datetime import date


def build_record(indicador, valor, unidad, year, fuente, url,
                 metodo="extraccion_api", estado="extraido"):
    return {
        "id": f"itaipu-{indicador}-{year}",
        "entidad": "Itaipú Binacional",
        "entidad_id": "itaipu",
        "indicador": indicador,
        "valor": valor,
        "unidad": unidad,
        "fecha_inicio": f"{year}-01-01",
        "fecha_fin": f"{year}-12-31",
        "fuente": fuente,
        "documento": None,
        "url": url,
        "fecha_publicacion": None,
        "fecha_extraccion": date.today().isoformat(),
        "metodo_extraccion": metodo,
        "estado_verificacion": estado,
    }
```

- [x] **Step 2: Create connector**

Create `connectors/itaipu/connector.py`:

```python
import json
import urllib.request

from . import extractor, metadata, normalizer

CSV_URL = ("https://ons-aws-prod-opendata.s3.amazonaws.com/"
           "dataset/geracao_itaipu/GERACAO_ITAIPU.csv")


def fetch(url=None):
    """Descarga CSV del ONS."""
    if url is None:
        url = CSV_URL
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8")


def extract(text):
    """Parsea CSV y retorna filas horarias."""
    return extractor.parse_csv(text)


def normalize(rows):
    """Agrega a base anual y convierte a GWh."""
    yearly = normalizer.aggregate_yearly(rows)
    result = []
    for y in yearly:
        result.append(("generacion_total", normalizer.mw_to_gwh(y["generacion_total_mw"]), "GWh", y["year"]))
        result.append(("generacion_sector_60hz", normalizer.mw_to_gwh(y["generacion_60hz_mw"]), "GWh", y["year"]))
        result.append(("generacion_sector_50hz", normalizer.mw_to_gwh(y["generacion_50hz_mw"]), "GWh", y["year"]))
        result.append(("suministro_brasil", normalizer.mw_to_gwh(y["suministro_brasil_mw"]), "GWh", y["year"]))
        result.append(("suministro_paraguay", normalizer.mw_to_gwh(y["suministro_paraguay_mw"]), "GWh", y["year"]))
    return result


def build(normalized, url=CSV_URL):
    """Construye registros con trazabilidad."""
    records = []
    for indicador, valor, unidad, year in normalized:
        records.append(metadata.build_record(indicador, valor, unidad, year, fuente="ONS Brasil", url=url))
    return records


def store(records, path):
    """Guarda registros en JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
```

- [x] **Step 3: Commit**

```bash
git add connectors/itaipu/metadata.py connectors/itaipu/connector.py
git commit -m "feat(itaipu): conector con fetch/extract/normalize/build/store"
```

---

### Task 5: Crear run.py y tests de integración

**Files:**
- Create: `connectors/itaipu/run.py`
- Create: `connectors/itaipu/tests/test_connector.py`

- [x] **Step 1: Write the failing test**

Create `connectors/itaipu/tests/test_connector.py`:

```python
import os
import tempfile
import unittest
from .. import connector

FIXTURE = os.path.join(os.path.dirname(__file__), "..", "fixtures", "itaipu_sample.csv")


class TestConnector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FIXTURE, encoding="utf-8") as f:
            text = f.read()
        cls.rows = connector.extract(text)
        cls.normalized = connector.normalize(cls.rows)
        cls.records = connector.build(cls.normalized)

    def test_extract_returns_rows(self):
        self.assertGreater(len(self.rows), 0)

    def test_normalize_returns_yearly(self):
        self.assertGreater(len(self.normalized), 0)

    def test_build_returns_records(self):
        self.assertGreater(len(self.records), 0)

    def test_record_has_required_fields(self):
        rec = self.records[0]
        for field in ("id", "entidad", "entidad_id", "indicador", "valor", "unidad",
                      "fecha_inicio", "fecha_fin", "fuente", "url",
                      "fecha_extraccion", "metodo_extraccion", "estado_verificacion"):
            self.assertIn(field, rec)

    def test_record_entidad_is_itaipu(self):
        rec = self.records[0]
        self.assertEqual(rec["entidad"], "Itaipú Binacional")
        self.assertEqual(rec["entidad_id"], "itaipu")

    def test_store_writes_json(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "out.json")
            connector.store(self.records, path)
            self.assertTrue(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Run test to verify it fails**

Run: `python -m unittest connectors.itaipu.tests.test_connector`
Expected: FAIL with ImportError

- [x] **Step 3: Create run.py**

Create `connectors/itaipu/run.py`:

```python
import os
import sys

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from connectors.itaipu import connector

OUT = os.path.join("www", "datos", "itaipu-indicadores.json")


def main():
    print("Itaipú connector: descargando datos del ONS...")
    text = connector.fetch()
    rows = connector.extract(text)
    print(f"  {len(rows)} registros horarios parseados")
    normalized = connector.normalize(rows)
    records = connector.build(normalized)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    connector.store(records, OUT)
    print(f"Itaipú connector: {len(records)} indicadores -> {OUT}")
    for r in records:
        print(f"  {r['indicador']}: {r['valor']:.1f} {r['unidad']} ({r['fecha_inicio'][:4]}) [{r['estado_verificacion']}]")


if __name__ == "__main__":
    main()
```

- [x] **Step 4: Run test to verify it passes**

Run: `python -m unittest connectors.itaipu.tests.test_connector`
Expected: OK (6 tests)

- [x] **Step 5: Commit**

```bash
git add connectors/itaipu/run.py connectors/itaipu/tests/test_connector.py
git commit -m "feat(itaipu): run.py y tests de integración"
```

---

### Task 6: Ejecutar conector y verificar datos

**Files:**
- Modify: `www/datos/itaipu-indicadores.json` (auto-generated)

- [x] **Step 1: Run connector**

Run: `python connectors/itaipu/run.py`
Expected: Indicadores generados para 2024 (basado en fixture)

- [x] **Step 2: Verify output file exists**

```bash
python -c "import json; d=json.load(open('www/datos/itaipu-indicadores.json','r',encoding='utf-8')); print(f'{len(d)} records')"
```

- [x] **Step 3: Run all tests**

Run: `python -m unittest connectors.itaipu.tests.test_extractor connectors.itaipu.tests.test_connector`
Expected: OK (11 tests)

- [x] **Step 4: Commit**

```bash
git add www/datos/itaipu-indicadores.json
git commit -m "datos: itaipu-indicadores.json generado desde ONS"
```

---

## Self-Review

1. **Spec coverage:** ✅ Conector independiente, fetch ONS, extract CSV, normalize, build records, store, tests
2. **Placeholder scan:** ✅ No TBD/TODO, todo tiene código concreto
3. **Type consistency:** ✅ Mismo schema que ANDE, entidad_id="itaipu"
