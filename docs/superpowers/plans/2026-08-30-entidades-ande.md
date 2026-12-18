# Plan: Sistema de Entidades ANDE (Opción A — Mínimo)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Estado:** Completado (2026-12-17) · `entidades.json`, `entidad.py` y `entidad_id` en uso

**Goal:** Crear un registro de entidades con IDs canónicos y actualizar el schema para que cada registro use un `entidad_id` en lugar de un string plano.

**Architecture:** JSON registry + module de lookup + actualización de schema. Las entidades existentes (ANDE, Itaipú, Yacyretá) obtienen IDs canónicos (`ande`, `itaipu`, `yacyreta`). El campo `entidad` se mantiene como nombre display, `entidad_id` se agrega como ID normalizado.

**Tech Stack:** Python 3.10+, JSON, unittest

---

## Archivos a crear/modificar

| Archivo | Responsabilidad |
|---------|----------------|
| `connectors/ande/entidades.json` | Registro de entidades (nuevo) |
| `connectors/ande/entidad.py` | Lookup functions (nuevo) |
| `connectors/ande/metadata.py` | Agregar `entidad_id` al schema |
| `connectors/ande/curados.py` | Usar entity IDs en registros |
| `connectors/ande/tests/test_entidad.py` | Tests del sistema (nuevo) |
| `connectors/ande/tests/test_curados.py` | Actualizar tests existentes |

---

### Task 1: Crear registro de entidades

**Files:**
- Create: `connectors/ande/entidades.json`

- [x] **Step 1: Crear el archivo JSON con las entidades conocidas**

```json
{
  "ande": {
    "id": "ande",
    "nombre": "Administración Nacional de Electricidad",
    "tipo": "estatal",
    "sector": "energia",
    "sigla": "ANDE",
    "url": "https://www.ande.gov.py"
  },
  "itaipu": {
    "id": "itaipu",
    "nombre": "Itaipú Binacional",
    "tipo": "binacional",
    "sector": "energia",
    "sigla": "ITAIPU",
    "url": "https://www.itaipu.gov.py"
  },
  "yacyreta": {
    "id": "yacyreta",
    "nombre": "Entidad Binacional Yacyretá",
    "tipo": "binacional",
    "sector": "energia",
    "sigla": "EBY",
    "url": "https://www.yacyreta.gov.py"
  }
}
```

- [x] **Step 2: Commit**

```bash
git add connectors/ande/entidades.json
git commit -m "feat(ande): crear registro de entidades con IDs canónicos"
```

---

### Task 2: Crear módulo de lookup

**Files:**
- Create: `connectors/ande/entidad.py`
- Create: `connectors/ande/tests/test_entidad.py`

- [x] **Step 1: Escribir test fallido**

```python
# connectors/ande/tests/test_entidad.py
import unittest
from .. import entidad


class TestEntidad(unittest.TestCase):
    def test_get_por_id(self):
        e = entidad.get("ande")
        self.assertEqual(e["nombre"], "Administración Nacional de Electricidad")
        self.assertEqual(e["tipo"], "estatal")

    def test_get_por_id_itaipu(self):
        e = entidad.get("itaipu")
        self.assertEqual(e["sigla"], "ITAIPU")

    def test_get_inexistente(self):
        e = entidad.get("noexiste")
        self.assertIsNone(e)

    def test_listar_ids(self):
        ids = entidad.listar_ids()
        self.assertIn("ande", ids)
        self.assertIn("itaipu", ids)
        self.assertIn("yacyreta", ids)

    def test_nombre_a_id(self):
        eid = entidad.nombre_a_id("ANDE")
        self.assertEqual(eid, "ande")

    def test_nombre_a_id_case_insensitive(self):
        eid = entidad.nombre_a_id("itaipú")
        self.assertEqual(eid, "itaipu")

    def test_nombre_a_id_desconocido(self):
        eid = entidad.nombre_a_id("Entidad Desconocida")
        self.assertIsNone(eid)


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Ejecutar test para verificar que falla**

Run: `python -m unittest connectors.ande.tests.test_entidad`
Expected: FAIL con ImportError o AttributeError

- [x] **Step 3: Implementar el módulo de lookup**

```python
# connectors/ande/entidad.py
import json
import os
import unicodedata

_REGISTRO = None
_RUTA = os.path.join(os.path.dirname(__file__), "entidades.json")


def _cargar():
    global _REGISTRO
    if _REGISTRO is None:
        with open(_RUTA, encoding="utf-8") as f:
            _REGISTRO = json.load(f)
    return _REGISTRO


def get(entidad_id):
    """Retorna dict de la entidad o None."""
    return _cargar().get(entidad_id)


def listar_ids():
    """Retorna lista de IDs canónicos."""
    return list(_cargar().keys())


def _normalizar(texto):
    """Quita tildes y pasa a minúsculas."""
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def nombre_a_id(nombre):
    """Convierte nombre display a ID canónico. None si no encuentra."""
    normalizado = _normalizar(nombre)
    for eid, meta in _cargar().items():
        if _normalizar(meta["nombre"]) == normalizado:
            return eid
        if _normalizar(meta.get("sigla", "")) == normalizado:
            return eid
    return None
```

- [x] **Step 4: Ejecutar test para verificar que pasa**

Run: `python -m unittest connectors.ande.tests.test_entidad`
Expected: OK (7 tests)

- [x] **Step 5: Commit**

```bash
git add connectors/ande/entidad.py connectors/ande/tests/test_entidad.py
git commit -m "feat(ande): módulo de lookup de entidades con tests"
```

---

### Task 3: Actualizar schema con `entidad_id`

**Files:**
- Modify: `connectors/ande/metadata.py:6-25`
- Create: `connectors/ande/tests/test_entidad_schema.py`

- [x] **Step 1: Escribir test fallido**

```python
# connectors/ande/tests/test_entidad_schema.py
import unittest
from .. import metadata


class TestEntidadSchema(unittest.TestCase):
    def test_build_record_incluye_entidad_id(self):
        rec = metadata.build_record(
            "test_ind", 100, "GWh", "2025",
            fuente="Test", url="http://test.com", entidad="ANDE")
        self.assertIn("entidad_id", rec)
        self.assertEqual(rec["entidad_id"], "ande")

    def test_build_record_id_incluye_entidad_id(self):
        rec = metadata.build_record(
            "test_ind", 100, "GWh", "2025",
            fuente="Test", url="http://test.com", entidad="ANDE")
        self.assertTrue(rec["id"].startswith("ande-"))


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: Ejecutar test para verificar que falla**

Run: `python -m unittest connectors.ande.tests.test_entidad_schema`
Expected: FAIL con AssertionError (entidad_id not in record)

- [x] **Step 3: Actualizar metadata.py**

```python
# connectors/ande/metadata.py
from datetime import date

from . import entidad, normalizer


def build_record(indicador, valor, unidad, periodo_text, fuente, url,
                 metodo="extraccion_html", estado="extraido", entidad="ANDE",
                 documento=None, fecha_publicacion=None):
    eid = entidad.nombre_a_id(entidad) if isinstance(entidad, str) else entidad
    if eid is None:
        eid = "ande"
    fi, ff = normalizer.parse_period(periodo_text)
    return {
        "id": f"{eid}-{indicador}-{fi}",
        "entidad": entidad,
        "entidad_id": eid,
        "indicador": indicador,
        "valor": valor,
        "unidad": unidad,
        "fecha_inicio": fi,
        "fecha_fin": ff,
        "fuente": fuente,
        "documento": documento,
        "url": url,
        "fecha_publicacion": fecha_publicacion,
        "fecha_extraccion": date.today().isoformat(),
        "metodo_extraccion": metodo,
        "estado_verificacion": estado,
    }
```

- [x] **Step 4: Ejecutar test para verificar que pasa**

Run: `python -m unittest connectors.ande.tests.test_entidad_schema`
Expected: OK (2 tests)

- [x] **Step 5: Commit**

```bash
git add connectors/ande/metadata.py connectors/ande/tests/test_entidad_schema.py
git commit -m "feat(ande): agregar entidad_id al schema de registros"
```

---

### Task 4: Actualizar curados con entity IDs

**Files:**
- Modify: `connectors/ande/curados.py`
- Modify: `connectors/ande/tests/test_curados.py`

- [x] **Step 1: Actualizar curados.py para usar entidad_id**

```python
# connectors/ande/curados.py
from . import metadata

URL_ITAIPU = ("https://www.itaipu.gov.py/noticias/energia/"
              "itaipu-suministro-25-768-gwh-de-energia-electrica-a-paraguay-en-el-2025")
URL_YACYRETA = ("https://paraguayoindependiente.com/2026/01/21/"
                "yacyreta-muestra-una-senal-preocupante-para-paraguay/")


def _r(indicador, valor, unidad, periodo, fuente, url, entidad="ANDE"):
    return metadata.build_record(
        indicador, valor, unidad, periodo, fuente=fuente, url=url,
        metodo="extraccion_manual", estado="verificado", entidad=entidad)


CURADOS = [
    _r("generacion_itaipu_paraguay", 25768.0, "GWh", "2025",
       "Itaipú Binacional", URL_ITAIPU, entidad="Itaipú Binacional"),
    _r("generacion_yacyreta_paraguay", 3081.0, "GWh", "2025",
       "Entidad Binacional Yacyretá", URL_YACYRETA, entidad="Entidad Binacional Yacyretá"),
    _r("generacion_yacyreta_total", 16103.0, "GWh", "2025",
       "Entidad Binacional Yacyretá", URL_YACYRETA, entidad="Entidad Binacional Yacyretá"),
]
```

- [x] **Step 2: Actualizar test_curados.py**

```python
# connectors/ande/tests/test_curados.py
import unittest
from .. import curados


class TestCurados(unittest.TestCase):
    def test_tres_registros(self):
        self.assertEqual(len(curados.CURADOS), 3)

    def test_valores_y_estado(self):
        d = {r["indicador"]: r for r in curados.CURADOS}
        self.assertEqual(d["generacion_itaipu_paraguay"]["valor"], 25768.0)
        self.assertEqual(d["generacion_itaipu_paraguay"]["unidad"], "GWh")
        self.assertEqual(d["generacion_itaipu_paraguay"]["estado_verificacion"], "verificado")
        self.assertEqual(d["generacion_yacyreta_paraguay"]["valor"], 3081.0)
        self.assertEqual(d["generacion_yacyreta_total"]["valor"], 16103.0)
        for r in curados.CURADOS:
            self.assertTrue(r["url"].startswith("http"))

    def test_entidad_ids_correctos(self):
        d = {r["indicador"]: r for r in curados.CURADOS}
        self.assertEqual(d["generacion_itaipu_paraguay"]["entidad_id"], "itaipu")
        self.assertEqual(d["generacion_yacyreta_paraguay"]["entidad_id"], "yacyreta")
        self.assertEqual(d["generacion_yacyreta_total"]["entidad_id"], "yacyreta")

    def test_entidad_names_correctos(self):
        d = {r["indicador"]: r for r in curados.CURADOS}
        self.assertEqual(d["generacion_itaipu_paraguay"]["entidad"], "Itaipú Binacional")
        self.assertEqual(d["generacion_yacyreta_paraguay"]["entidad"], "Entidad Binacional Yacyretá")


if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 3: Ejecutar tests para verificar que pasan**

Run: `python -m unittest connectors.ande.tests.test_curados`
Expected: OK (5 tests)

- [x] **Step 4: Ejecutar todos los tests del paquete**

Run: `python -m unittest connectors.ande.tests.test_entidad connectors.ande.tests.test_entidad_schema connectors.ande.tests.test_curados connectors.ande.tests.test_connector connectors.ande.tests.test_extractor connectors.ande.tests.test_extractor_pdf connectors.ande.tests.test_normalizer connectors.ande.tests.test_validators connectors.ande.tests.test_connector_pdf`
Expected: OK (todos pasan)

- [x] **Step 5: Commit**

```bash
git add connectors/ande/curados.py connectors/ande/tests/test_curados.py
git commit -m "feat(ande): curados usa entidad_id para Itaipú/Yacyretá"
```

---

### Task 5: Regenerar datos y verificar

**Files:**
- Modify: `www/datos/ande-indicadores.json` (auto-generated)
- Modify: `www/datos/ande-indicadores-mvp.json` (auto-generated)

- [x] **Step 1: Ejecutar conector para regenerar datos**

Run: `python connectors/ande/run.py`
Expected: 75 indicadores generados con campo `entidad_id`

- [x] **Step 2: Verificar que registros Itaipú/Yacyretá tienen entidad_id correcto**

```bash
python -c "import json; d=json.load(open('www/datos/ande-indicadores.json','r',encoding='utf-8')); [print(f'{r[\"indicador\"]}: entidad_id={r[\"entidad_id\"]}') for r in d if 'itaipu' in r['indicador'] or 'yacyreta' in r['indicador']]"
```

Expected:
```
generacion_itaipu_paraguay: entidad_id=itaipu
generacion_yacyreta_paraguay: entidad_id=yacyreta
generacion_yacyreta_total: entidad_id=yacyreta
```

- [x] **Step 3: Ejecutar tests completos**

Run: `python -m unittest connectors.ande.tests.test_entidad connectors.ande.tests.test_entidad_schema connectors.ande.tests.test_curados connectors.ande.tests.test_connector connectors.ande.tests.test_extractor connectors.ande.tests.test_extractor_pdf connectors.ande.tests.test_normalizer connectors.ande.tests.test_validators connectors.ande.tests.test_connector_pdf`
Expected: OK (todos pasan)

- [x] **Step 4: Commit**

```bash
git add www/datos/ande-indicadores.json www/datos/ande-indicadores-mvp.json
git commit -m "datos: regenerados con entidad_id en todos los registros"
```

---

## Self-Review

1. **Spec coverage:** ✅ Entity registry (JSON) + lookup module + schema update + curados update + tests
2. **Placeholder scan:** ✅ No TBD/TODO, todo tiene código concreto
3. **Type consistency:** ✅ `entidad_id` es string en todos lados, `entidad` se mantiene como display name
