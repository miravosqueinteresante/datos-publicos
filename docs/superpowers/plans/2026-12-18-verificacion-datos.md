# Verificación operativa de datos publicados — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Estado:** Ejecutado (2026-12-18) · 15/15 tareas completas · revisión final de rama con veredicto "With fixes" y ola de correcciones re-revisada.

**Goal:** Hacer operativo el modelo de verificación del proyecto: todo dato publicado en `www/datos/` pasa controles automáticos demostrables y una falla impide publicar datos nuevos sin romper el sitio.

**Architecture:** Paquete `verification/` independiente de `connectors/` con checks en cuatro niveles (estructura, invariantes, recálculo desde la fuente, evidencia), asignación de `estado_verificacion` por registro y manifiesto de evidencia en `data/verificacion/`. Los conectores publican de forma atómica solo si la verificación pasa.

**Tech Stack:** Python 3.10+ (CI 3.11), `unittest`, stdlib (`json`, `csv`, `hashlib`, `urllib`, `dataclasses`, `argparse`), `openpyxl` solo para verificar reclamos locales. Sin dependencias nuevas para el verificador.

**Spec:** `docs/superpowers/specs/2026-12-18-verificacion-datos-design.md`

## Global Constraints

- `verification/` **no importa** `connectors/` ni `scripts/`: la independencia es la razón de existir del paquete.
- `--offline` usa solo stdlib: sin red y sin `pdfplumber`/`openpyxl` (imports pesados, lazy, dentro de las funciones que los necesitan).
- Los tests unitarios no usan red: fuentes y descargas se inyectan (`fetcher`) o se simulan.
- Manifiestos en `data/verificacion/<dataset>.json`; nunca se commitean logs de cada corrida.
- Nunca sobrescribir un JSON publicado si hay un hallazgo bloqueante: escritura atómica (`.tmp` + `os.replace`).
- Python 3.10 compatible (sin `match` obligatorio, sin `tomllib`).
- Documentación en español; identificadores y mensajes de código en español.
- No versionar `MUCHOTEXTO DATA - DOCUMENTO MAESTRO.md` (regla de `AGENTS.md`).
- Cada tarea termina con la suite completa en verde y un commit propio.

## Review Focus

Las cinco clases de entrada que el spec implica pero ningún test de tarea ejercita por sí solo; cada una queda fijada con un test en la tarea indicada.

1. **Valor alterado o truncado en un JSON publicado** → el hash offline y el recálculo N3 deben detectarlo (Tasks 4 y 9).
2. **Fuente caída, lenta o 403** → `no_ejecutado` con motivo, sin bloquear ni ascender el estado de un registro (Task 7).
3. **CSV del ONS del año en curso incompleto o fila malformada** → el recálculo debe reproducir exactamente el agregado del conector; una fila malformada es `no_ejecutado`, nunca un año parcial silencioso (Task 9).
4. **Unidad cambiada o período solapado** → N1/N2 deben detectarlo (Task 1).
5. **Manifiesto desactualizado tras regenerar un dataset local** → el deploy falla de forma clara y no publica sin evidencia (Tasks 4 y 14).

---

## Fase 1 — Base del verificador (sin compuerta)

### Task 1: Modelo y chequeos estructurales (N1)

**Files:**
- Create: `verification/__init__.py` (`__version__ = "0.1.0"`)
- Create: `verification/model.py`
- Create: `verification/checks.py`
- Create: `verification/tests/__init__.py`
- Create: `verification/tests/test_checks.py`

**Interfaces:**
- Produces: `Hallazgo(check: str, nivel: str, resultado: str, detalle: str, record_id: str | None = None)` (frozen dataclass); `ResultadoRecompute(check: str, cubiertos: set[str], discrepancias: list[dict], no_ejecutado: str | None = None)`; `chequeos_estructurales(records: list[dict], *, requeridos=REQUERIDOS, unidades=UNIDADES) -> list[Hallazgo]`.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_checks.py
import unittest
from verification.checks import chequeos_estructurales

def reg(**kw):
    base = {"id": "ande-consumo_total-2025-01-01", "entidad": "ANDE", "entidad_id": "ande",
            "indicador": "consumo_total", "valor": 29418.538, "unidad": "GWh",
            "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31", "fuente": "ANDE",
            "url": "https://www.ande.gov.py/x.pdf", "fecha_extraccion": "2026-12-18",
            "metodo_extraccion": "extraccion_pdf", "estado_verificacion": "extraido"}
    base.update(kw)
    return base

class TestEstructura(unittest.TestCase):
    def test_registro_valido_sin_hallazgos(self):
        self.assertEqual(chequeos_estructurales([reg()]), [])

    def test_campo_faltante(self):
        r = reg(); del r["url"]
        hs = chequeos_estructurales([r])
        self.assertEqual([h.resultado for h in hs], ["falla"])
        self.assertEqual(hs[0].record_id, "ande-consumo_total-2025-01-01")
        self.assertIn("url", hs[0].detalle)

    def test_id_duplicado(self):
        hs = chequeos_estructurales([reg(), reg(valor=1.0)])
        self.assertTrue(any(h.resultado == "falla" and "duplicado" in h.detalle for h in hs))

    def test_unidad_desconocida(self):
        hs = chequeos_estructurales([reg(unidad="TW")])
        self.assertTrue(any("unidad" in h.detalle for h in hs))

    def test_periodo_invalido(self):
        hs = chequeos_estructurales([reg(fecha_inicio="2025-12-31", fecha_fin="2025-01-01")])
        self.assertTrue(any("período" in h.detalle for h in hs))

    def test_periodos_superpuestos_mismo_indicador(self):
        hs = chequeos_estructurales([reg(), reg(id="otro-id", fecha_inicio="2025-06-01", fecha_fin="2026-05-31")])
        self.assertTrue(any("superpuesto" in h.detalle for h in hs))

    def test_valor_no_numerico(self):
        hs = chequeos_estructurales([reg(valor="29418,5")])
        self.assertTrue(any("valor" in h.detalle for h in hs))

    def test_estado_desconocido(self):
        hs = chequeos_estructurales([reg(estado_verificacion="ok")])
        self.assertTrue(any("estado" in h.detalle for h in hs))
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_checks -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification'`.

- [x] **Step 3: Implementar `verification/model.py` y `verification/checks.py`**

`REQUERIDOS` = los 12 campos del schema del maestro §9 (`id, entidad, indicador, valor, unidad, fecha_inicio, fecha_fin, fuente, url, fecha_extraccion, metodo_extraccion, estado_verificacion`). `UNIDADES` = `{"GWh","MWh","kWh","MW","%","clientes","G/kWh"}`. `ESTADOS` = `{"verificado","extraido","revisado","en_conflicto","obsoleto","requiere_revision"}`. Fechas con `datetime.date.fromisoformat`; duplicado por `(indicador, fecha_inicio, fecha_fin, round(valor, 3))`; superposición solo entre registros del mismo indicador usando intervalos inclusivos.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_checks -v`
Expected: 8 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): modelo y chequeos estructurales N1"
```

---

### Task 2: Registro de datasets y CLI offline

**Files:**
- Create: `verification/datasets.py`
- Create: `verification/cli.py`
- Create: `verification/__main__.py`
- Create: `verification/tests/test_cli.py`

**Interfaces:**
- Consumes: `chequeos_estructurales` de Task 1.
- Produces: `DatasetSpec(nombre, ruta, formato, invariantes=(), recompute=None, fuente_urls=(), derivado_de=None, local=False)`; `DATASETS: dict[str, DatasetSpec]` con 8 entradas; `cargar(nombre) -> tuple[DatasetSpec, object]`; `main(argv: list[str] | None = None) -> int` (0 ok, 1 falla bloqueante, 2 uso inválido).

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_cli.py
import io, unittest
from contextlib import redirect_stdout
from verification.cli import main
from verification.datasets import DATASETS

class TestCLI(unittest.TestCase):
    def test_registro_de_ocho_datasets(self):
        self.assertEqual(sorted(DATASETS), sorted([
            "ande", "ande-mvp", "itaipu", "yacyreta",
            "reclamos", "arbolado", "emergencia", "grafo"]))

    def test_offline_sobre_el_repo_no_falla(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--offline"]), 0)
        self.assertIn("ande", buf.getvalue())

    def test_dataset_desconocido_sale_2(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--offline", "--dataset", "inexistente"]), 2)
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_cli -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.cli'`.

- [x] **Step 3: Implementar `datasets.py`, `cli.py`, `__main__.py`**

`DATASETS` apunta a los JSON reales de `www/datos/`. `formato` es `"registros"` para ande, ande-mvp, itaipu, yacyreta; `"objeto"` para reclamos, arbolado, emergencia, grafo. En esta tarea `--offline` aplica N1 solo a `formato == "registros"`; los objetos emiten un `Hallazgo` `no_ejecutado` con detalle `"chequeos de objeto pendientes"` (se implementan en Task 12). Sin `--dataset`, recorre todos. `--offline` imprime una línea por dataset con el resultado agregado.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_cli -v` y `python -m verification --offline`
Expected: 3 tests OK; el comando sale 0 e imprime los 8 datasets.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): registro de datasets y CLI offline"
```

---

### Task 3: Asignación de estados por registro

**Files:**
- Create: `verification/estados.py`
- Create: `verification/tests/test_estados.py`

**Interfaces:**
- Consumes: `Hallazgo`, `ResultadoRecompute` (Task 1).
- Produces: `asignar_estados(records: list[dict], hallazgos: list[Hallazgo], recomputes: list[ResultadoRecompute]) -> tuple[list[dict], dict[str, list[str]]]`; devuelve copias con `estado_verificacion` seteado y motivos por `id`. No muta la lista de entrada.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_estados.py
import unittest
from verification.estados import asignar_estados
from verification.model import Hallazgo, ResultadoRecompute

def rec(i, estado="extraido", metodo="extraccion_pdf"):
    return {"id": i, "indicador": "x", "valor": 1.0, "metodo_extraccion": metodo,
            "estado_verificacion": estado}

class TestEstados(unittest.TestCase):
    def test_sin_hallazgos_queda_extraido(self):
        rs, motivos = asignar_estados([rec("a")], [], [])
        self.assertEqual(rs[0]["estado_verificacion"], "extraido")
        self.assertEqual(motivos, {})

    def test_curado_manual_queda_revisado(self):
        rs, _ = asignar_estados([rec("a", metodo="extraccion_manual")], [], [])
        self.assertEqual(rs[0]["estado_verificacion"], "revisado")

    def test_n3_cubierto_queda_verificado(self):
        rs, _ = asignar_estados([rec("a")], [], [ResultadoRecompute("N3-x", {"a"}, [])])
        self.assertEqual(rs[0]["estado_verificacion"], "verificado")

    def test_falla_n1_requiere_revision_con_motivo(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "a")
        rs, motivos = asignar_estados([rec("a")], [h], [])
        self.assertEqual(rs[0]["estado_verificacion"], "requiere_revision")
        self.assertEqual(motivos["a"], ["falta url"])

    def test_discrepancia_n3_en_conflicto(self):
        r = ResultadoRecompute("N3-x", {"a"}, [{"id": "a", "publicado": 1.0, "esperado": 2.0}])
        rs, motivos = asignar_estados([rec("a")], [], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "en_conflicto")
        self.assertIn("2.0", motivos["a"][0])

    def test_no_ejecutado_no_asciende(self):
        r = ResultadoRecompute("N3-x", set(), [], no_ejecutado="fuente caída")
        rs, _ = asignar_estados([rec("a")], [], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "extraido")

    def test_falla_gana_a_discrepancia(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "a")
        r = ResultadoRecompute("N3-x", {"a"}, [{"id": "a", "publicado": 1.0, "esperado": 2.0}])
        rs, _ = asignar_estados([rec("a")], [h], [r])
        self.assertEqual(rs[0]["estado_verificacion"], "requiere_revision")

    def test_no_muta_la_entrada(self):
        original = rec("a")
        asignar_estados([original], [], [])
        self.assertEqual(original["estado_verificacion"], "extraido")
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_estados -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.estados'`.

- [x] **Step 3: Implementar `asignar_estados`**

Prioridad: `requiere_revision` (falla N1/N2) > `en_conflicto` (discrepancia N3) > `verificado` (cubierto por N3) > `revisado` (método manual) > `extraido`. Los hallazgos de nivel N4 nunca cambian el estado.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_estados -v`
Expected: 8 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): estados por registro"
```

---

### Task 4: Manifiesto de evidencia y verificación offline

**Files:**
- Create: `verification/manifiesto.py`
- Create: `verification/tests/test_manifiesto.py`

**Interfaces:**
- Consumes: `DatasetSpec` (Task 2), `Hallazgo`/`ResultadoRecompute` (Task 1).
- Produces: `sha256_archivo(path) -> str`; `construir_manifiesto(dataset, data_path, records, hallazgos, recomputes, fuentes) -> dict`; `escribir_manifiesto(path, m)`; `leer_manifiesto(path)`; `ruta_manifiesto(nombre, base="data/verificacion") -> str`; `verificar_offline(dataset, data_path, base="data/verificacion") -> list[Hallazgo]`.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_manifiesto.py
import json, os, tempfile, unittest
from verification.datasets import DatasetSpec
from verification.manifiesto import (construir_manifiesto, escribir_manifiesto,
                                     leer_manifiesto, verificar_offline)

SPEC = DatasetSpec("prueba", "datos.json", "registros")

def datos(valor=1.0):
    return [{"id": "p-1", "indicador": "x", "valor": valor, "unidad": "GWh",
             "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31",
             "estado_verificacion": "extraido"}]

class TestManifiesto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.data = os.path.join(self.dir, "datos.json")
        self.base = os.path.join(self.dir, "verificacion")
        os.makedirs(self.base)
        with open(self.data, "w", encoding="utf-8") as f:
            json.dump(datos(), f)

    def tearDown(self):
        self.tmp.cleanup()

    def _manifest(self):
        m = construir_manifiesto(SPEC, self.data, datos(), [], [], [])
        escribir_manifiesto(os.path.join(self.base, "prueba.json"), m)
        return m

    def test_roundtrip(self):
        m = self._manifest()
        self.assertEqual(leer_manifiesto(os.path.join(self.base, "prueba.json"))["dataset"], m["dataset"])

    def test_offline_ok(self):
        self._manifest()
        self.assertEqual([h for h in verificar_offline(SPEC, self.data, self.base) if h.resultado == "falla"], [])

    def test_offline_detecta_json_modificado(self):
        self._manifest()
        with open(self.data, "w", encoding="utf-8") as f:
            json.dump(datos(valor=99.0), f)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertTrue(any(h.resultado == "falla" and "hash" in h.detalle for h in hs))

    def test_offline_manifiesto_ausente_es_no_ejecutado(self):
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertEqual([h.resultado for h in hs], ["no_ejecutado"])

    def test_offline_detecta_resumen_inconsistente(self):
        m = self._manifest()
        m["resumen"]["estados"] = {"verificado": 1}
        escribir_manifiesto(os.path.join(self.base, "prueba.json"), m)
        hs = verificar_offline(SPEC, self.data, self.base)
        self.assertTrue(any("estado" in h.detalle for h in hs))
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_manifiesto -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.manifiesto'`.

- [x] **Step 3: Implementar `manifiesto.py`**

Estructura del manifiesto exactamente como el spec §5.3: `dataset`, `sha256_dato`, `verificado_en` (UTC ISO), `herramienta` (`verification {__version__}`), `fuentes`, `checks` (agregados, no por registro), `resumen` (`registros`, `estados`), `motivos`. `verificar_offline`: manifiesto ausente → `no_ejecutado`; hash distinto → `falla` con `"hash"` en el detalle; conteo de estados distinto del resumen → `falla` con `"estado"`; cada id de `motivos` debe existir en el JSON.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_manifiesto -v`
Expected: 5 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): manifiesto de evidencia y chequeo offline"
```

---

## Fase 2 — Invariantes y ANDE

### Task 5: Invariantes independientes (N2)

**Files:**
- Create: `verification/invariantes.py`
- Create: `verification/tests/test_invariantes.py`

**Interfaces:**
- Consumes: `Hallazgo` (Task 1).
- Produces: `invariantes(nombre: str, records: list[dict]) -> list[Hallazgo]`.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_invariantes.py
import unittest
from verification.invariantes import invariantes

def r(indicador, valor, año=2025, unidad="GWh"):
    return {"id": f"x-{indicador}-{año}", "indicador": indicador, "valor": valor,
            "unidad": unidad, "fecha_inicio": f"{año}-01-01", "fecha_fin": f"{año}-12-31"}

class TestInvariantes(unittest.TestCase):
    def test_ande_perdidas_ok(self):
        rs = [r("perdidas_distribucion", 20.03, unidad="%"),
              r("perdidas_transmision", 4.37, unidad="%"),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertEqual(invariantes("ande", rs), [])

    def test_ande_perdidas_falla_marca_los_tres(self):
        rs = [r("perdidas_distribucion", 10.0, unidad="%"),
              r("perdidas_transmision", 4.37, unidad="%"),
              r("perdidas_totales", 24.40, unidad="%")]
        ids = {h.record_id for h in invariantes("ande", rs) if h.resultado == "falla"}
        self.assertEqual(ids, {"x-perdidas_distribucion-2025", "x-perdidas_transmision-2025", "x-perdidas_totales-2025"})

    def test_ande_consumo_consistente_con_perdidas(self):
        rs = [r("consumo_total", 29418.538),
              r("consumo_categoria_residencial", 7425.632545),
              r("consumo_categoria_electrointensivas", 5464.852192),
              r("consumo_categoria_otros", 6842.117693),
              r("consumo_categoria_industrial", 266.595986),
              r("consumo_categoria_gubernamental", 442.721865),
              r("consumo_categoria_muy_alta_tension", 253.382351),
              r("consumo_categoria_alta_tension", 886.324372),
              r("consumo_categoria_diferencial", 101.215024),
              r("consumo_categoria_alumbrado_publico", 236.466394),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertEqual(invariantes("ande", rs), [])

    def test_ande_consumo_inconsistente(self):
        rs = [r("consumo_total", 29418.538), r("consumo_categoria_residencial", 10000.0),
              r("perdidas_totales", 24.40, unidad="%")]
        self.assertTrue(any(h.resultado == "falla" for h in invariantes("ande", rs)))

    def test_itaipu_sectores_y_suministros(self):
        rs = [r("generacion_total", 100.0), r("generacion_sector_50hz", 40.0),
              r("generacion_sector_60hz", 60.0), r("suministro_paraguay", 30.0),
              r("suministro_brasil", 70.0)]
        self.assertEqual(invariantes("itaipu", rs), [])

    def test_itaipu_detecta_total_incoherente(self):
        rs = [r("generacion_total", 100.0), r("generacion_sector_50hz", 40.0),
              r("generacion_sector_60hz", 50.0)]
        self.assertTrue(any(h.resultado == "falla" for h in invariantes("itaipu", rs)))

    def test_yacyreta_ar_py_total(self):
        rs = [r("generacion_total", 100.0), r("suministro_argentina", 80.0),
              r("suministro_paraguay", 20.0)]
        self.assertEqual(invariantes("yacyreta", rs), [])

    def test_grupo_incompleto_no_falla(self):
        self.assertEqual(invariantes("itaipu", [r("generacion_total", 100.0)]), [])
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_invariantes -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.invariantes'`.

- [x] **Step 3: Implementar `invariantes.py`**

Reglas: pérdidas `|dist+trans-total| <= 0.05`; clientes `|suma_categorias-total| <= 1`; consumo: `ratio = (total - suma_categorias)/total` debe estar a `±0.02` de `perdidas_totales/100` (documentar en el módulo que `consumo_total` del SIN incluye pérdidas y la suma por categoría es energía facturada, BAGP p.15); Itaipú y Yacyretá: error relativo `<= 0.005` por año. Cada falla emite un `Hallazgo` con `record_id` de **cada** registro involucrado en el grupo que falla.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_invariantes -v`
Expected: 8 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): invariantes independientes N2"
```

---

### Task 6: Contraste ANDE contra valores oficiales (N3)

**Files:**
- Create: `verification/fixtures/ande_2025.json`
- Create: `verification/recompute/__init__.py`
- Create: `verification/recompute/ande.py`
- Create: `verification/tests/test_recompute_ande.py`

**Interfaces:**
- Consumes: `ResultadoRecompute` (Task 1).
- Produces: `verificar_ande(records: list[dict], contexto: dict | None = None) -> ResultadoRecompute` con `check="N3-valores-oficiales-ande"`.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_recompute_ande.py
import json, unittest
from verification.recompute.ande import verificar_ande

ANDE = json.load(open("www/datos/ande-indicadores.json", encoding="utf-8"))

class TestAnde(unittest.TestCase):
    def test_repo_cubre_valores_oficiales(self):
        r = verificar_ande(ANDE)
        self.assertEqual(r.discrepancias, [])
        self.assertTrue({"ande-consumo_total-2025-01-01", "ande-clientes_total-2025-01-01"} <= r.cubiertos)

    def test_detecta_valor_alterado(self):
        copia = [dict(x) for x in ANDE]
        next(x for x in copia if x["indicador"] == "consumo_total")["valor"] = 30000.0
        r = verificar_ande(copia)
        self.assertEqual(len(r.discrepancias), 1)
        self.assertEqual(r.discrepancias[0]["id"], "ande-consumo_total-2025-01-01")
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_recompute_ande -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.recompute'`.

- [x] **Step 3: Implementar el fixture y `recompute/ande.py`**

`verification/fixtures/ande_2025.json` (valores del data map oficial, BAGP 2025 / Pliego 21):

```json
{
  "consumo_total": {"valor": 29419, "unidad": "GWh", "tol_rel": 0.001},
  "demanda_maxima": {"valor": 5280, "unidad": "MW", "tol_rel": 0.001},
  "factor_carga": {"valor": 63.6, "unidad": "%", "tol_rel": 0.001},
  "perdidas_totales": {"valor": 24.4, "unidad": "%", "tol_rel": 0.001},
  "perdidas_distribucion": {"valor": 20.03, "unidad": "%", "tol_rel": 0.001},
  "perdidas_transmision": {"valor": 4.37, "unidad": "%", "tol_rel": 0.001},
  "clientes_total": {"valor": 1680946, "unidad": "clientes", "tol_rel": 0.0}
}
```

Comparar contra registros con `fecha_inicio` de 2025; cubiertos = ids que coinciden; discrepancias = `{"id", "publicado", "esperado"}`. Es un contraste de regresión contra valores ya validados manualmente, no una re-extracción (documentarlo en el docstring).

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_recompute_ande -v`
Expected: 2 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): contraste N3 de ANDE contra valores oficiales"
```

---

### Task 7: Evidencia de fuentes (N4)

**Files:**
- Create: `verification/fuentes.py`
- Create: `verification/tests/test_fuentes.py`

**Interfaces:**
- Produces: `evidencia_url(url, fetcher=None, timeout=60) -> dict`; `evidencia_contenido(url, data: bytes) -> dict`; `evidencia_local(path) -> dict`. Nunca lanzan por errores de red/archivo.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_fuentes.py
import os, tempfile, unittest
from verification.fuentes import evidencia_url, evidencia_contenido, evidencia_local

SHA_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

class TestFuentes(unittest.TestCase):
    def test_url_ok(self):
        e = evidencia_url("https://x/y", fetcher=lambda u: b"abc")
        self.assertEqual(e["http"], 200)
        self.assertEqual(e["sha256"], SHA_ABC)
        self.assertEqual(e["bytes"], 3)

    def test_url_error_no_lanza(self):
        def roto(u): raise TimeoutError("timeout")
        e = evidencia_url("https://x/y", fetcher=roto)
        self.assertIn("TimeoutError", e["error"])
        self.assertNotIn("sha256", e)

    def test_contenido(self):
        self.assertEqual(evidencia_contenido("https://x/y", b"abc")["sha256"], SHA_ABC)

    def test_local(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.pdf")
            open(p, "wb").write(b"abc")
            e = evidencia_local(p)
            self.assertEqual(e["archivo"], "f.pdf")
            self.assertEqual(e["sha256"], SHA_ABC)
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_fuentes -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.fuentes'`.

- [x] **Step 3: Implementar `fuentes.py`**

`evidencia_url`: si `fetcher` es None usa `urllib.request.urlopen(url, timeout=timeout).read()`; devuelve `{"url", "http": 200, "sha256", "bytes", "obtenido_en"}`; cualquier excepción → `{"url", "error": f"{type(e).__name__}: {e}", "obtenido_en"}`. `evidencia_local` guarda solo el nombre del archivo, nunca la ruta absoluta.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_fuentes -v`
Expected: 4 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): evidencia de fuentes N4"
```

---

### Task 8: Pipeline fail-closed e integración ANDE

**Files:**
- Create: `verification/pipeline.py`
- Create: `verification/conocidos.json` (`{"excepciones": []}`)
- Create: `verification/tests/test_pipeline.py`
- Modify: `connectors/ande/run.py`

**Interfaces:**
- Consumes: Tasks 1–7.
- Produces: `VerificacionError(RuntimeError)`; `verificar_y_publicar(nombre, records, out_path, *, contexto=None, fuentes=None, recomputes=None, manifiesto_dir="data/verificacion", conocidos_path="verification/conocidos.json", spec=None) -> dict`.
- `RECOMPUTES: dict[str, Callable[[list[dict], dict | None], ResultadoRecompute]]` en `verification/recompute/__init__.py` (registra `"ande": verificar_ande`).

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_pipeline.py
import json, os, tempfile, unittest
from verification.datasets import DatasetSpec
from verification.model import Hallazgo, ResultadoRecompute
from verification.pipeline import VerificacionError, verificar_y_publicar

SPEC = DatasetSpec("prueba", "datos.json", "registros")
REC = {"id": "p-1", "entidad": "ANDE", "indicador": "x", "valor": 1.0, "unidad": "GWh",
       "fecha_inicio": "2025-01-01", "fecha_fin": "2025-12-31", "fuente": "ANDE",
       "url": "https://x/y", "fecha_extraccion": "2026-12-18",
       "metodo_extraccion": "extraccion_pdf", "estado_verificacion": "extraido"}

class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.out = os.path.join(self.dir, "datos.json")
        self.md = os.path.join(self.dir, "verificacion")
        self.conocidos = os.path.join(self.dir, "conocidos.json")
        json.dump({"excepciones": []}, open(self.conocidos, "w"))
        open(self.out, "w", encoding="utf-8").write('[{"id": "previo"}]')

    def tearDown(self):
        self.tmp.cleanup()

    def test_publica_cuando_todo_pasa(self):
        m = verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 manifiesto_dir=self.md, conocidos_path=self.conocidos)
        self.assertEqual(json.load(open(self.out))[0]["id"], "p-1")
        self.assertEqual(m["resumen"]["registros"], 1)

    def test_no_publica_si_falla_invariante(self):
        h = Hallazgo("N1-schema", "N1", "falla", "falta url", "p-1")
        with self.assertRaises(VerificacionError):
            verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 hallazgos_extra=[h], manifiesto_dir=self.md,
                                 conocidos_path=self.conocidos)
        self.assertEqual(json.load(open(self.out))[0]["id"], "previo")

    def test_no_publica_si_n3_discrepa(self):
        r = ResultadoRecompute("N3-x", {"p-1"}, [{"id": "p-1", "publicado": 1.0, "esperado": 2.0}])
        with self.assertRaises(VerificacionError):
            verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC, recomputes=[r],
                                 manifiesto_dir=self.md, conocidos_path=self.conocidos)
        self.assertEqual(json.load(open(self.out))[0]["id"], "previo")

    def test_conocido_degrada_a_aviso(self):
        h = Hallazgo("N2-x", "N2", "falla", "brecha documentada", "p-1")
        json.dump({"excepciones": [{"dataset": "prueba", "check": "N2-x", "motivo": "brecha", "fecha": "2026-12-18"}]},
                  open(self.conocidos, "w"))
        m = verificar_y_publicar("prueba", [dict(REC)], self.out, spec=SPEC,
                                 hallazgos_extra=[h], manifiesto_dir=self.md,
                                 conocidos_path=self.conocidos)
        self.assertEqual(m["resumen"]["estados"], {"requiere_revision": 1})
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_pipeline -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.pipeline'`.

- [x] **Step 3: Implementar `pipeline.py` e integrar ANDE**

Pipeline: N1 → N2 → N3 (si `spec.recompute` y hay contexto) → N4 (solo si `fuentes` viene dado) → excepciones conocidas → estados → si hay `requiere_revision`/`en_conflicto` lanzar `VerificacionError` sin tocar `out_path` → escribir JSON y manifiesto atómicamente.

En `connectors/ande/run.py`: `_download` devuelve `(path, data)`; se construye `fuentes = [evidencia_contenido(url, data) for url in SOURCES.values()]`; se reemplaza el bloque `validate_invariants` + `store` por:

```python
from verification.pipeline import verificar_y_publicar
...
verificar_y_publicar("ande", recs, OUT, fuentes=fuentes)
```

El archivo MVP se sigue escribiendo después, sin cambios en esta tarea (Task 13 lo integra).

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_pipeline -v` y `python -m unittest discover -s verification -t . -p "test_*.py"`
Expected: 4 tests OK y la suite de verificación completa OK.

- [x] **Step 5: Commit**

```bash
git add verification/ connectors/ande/run.py
git commit -m "feat(verificacion): pipeline fail-closed e integracion ANDE"
```

---

## Fase 3 — Itaipú

### Task 9: Recálculo independiente de Itaipú (N3) e integración

**Files:**
- Create: `verification/recompute/itaipu.py`
- Create: `verification/tests/test_recompute_itaipu.py`
- Create: `verification/fixtures/itaipu_ons.csv`
- Modify: `connectors/itaipu/connector.py` (agregar `fetch_raw`)
- Modify: `connectors/itaipu/run.py`

**Interfaces:**
- Produces: `recomputar(csv_text: str) -> dict[tuple[str, int], float]`; `verificar_itaipu(records, contexto) -> ResultadoRecompute` (`check="N3-recalculo-itaipu"`).
- Consumes: `contexto["ons_csv"]` (texto del CSV).

- [x] **Step 1: Escribir el test que falla**

`verification/fixtures/itaipu_ons.csv`:
```csv
din_instante;val_itaipu_total;val_itaipu_60hz;val_itaipu_50hz;val_itaipu_50hz_br;val_itaipu_br
2020-01-01 00:00:00;1000.0;600.0;400.0;100.0;700.0
2020-01-01 01:00:00;1000.0;600.0;400.0;100.0;700.0
```

```python
# verification/tests/test_recompute_itaipu.py
import unittest
from verification.recompute.itaipu import recomputar, verificar_itaipu

CSV = open("verification/fixtures/itaipu_ons.csv", encoding="utf-8").read()

def rec(indicador, valor):
    return {"id": f"itaipu-{indicador}-2020", "indicador": indicador, "valor": valor,
            "fecha_inicio": "2020-01-01", "fecha_fin": "2020-12-31"}

RECORDS = [rec("generacion_total", 2.0), rec("generacion_sector_60hz", 1.2),
           rec("generacion_sector_50hz", 0.8), rec("suministro_brasil", 1.4),
           rec("suministro_paraguay", 0.6)]

class TestItaipu(unittest.TestCase):
    def test_recomputa_fixture(self):
        self.assertEqual(recomputar(CSV), {
            ("generacion_total", 2020): 2.0, ("generacion_sector_60hz", 2020): 1.2,
            ("generacion_sector_50hz", 2020): 0.8, ("suministro_brasil", 2020): 1.4,
            ("suministro_paraguay", 2020): 0.6})

    def test_todo_coincide(self):
        r = verificar_itaipu(RECORDS, {"ons_csv": CSV})
        self.assertEqual(r.discrepancias, [])
        self.assertEqual(len(r.cubiertos), 5)

    def test_detecta_valor_alterado(self):
        rs = [dict(x) for x in RECORDS]
        rs[0]["valor"] = 99.0
        r = verificar_itaipu(rs, {"ons_csv": CSV})
        self.assertEqual(r.discrepancias[0]["id"], "itaipu-generacion_total-2020")

    def test_csv_malformado_no_ejecutado(self):
        r = verificar_itaipu(RECORDS, {"ons_csv": "din_instante;val_itaipu_total\n2020-01-01;x\n"})
        self.assertIsNotNone(r.no_ejecutado)
        self.assertEqual(r.cubiertos, set())

    def test_sin_csv_no_ejecutado(self):
        self.assertIsNotNone(verificar_itaipu(RECORDS, {}).no_ejecutado)
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_recompute_itaipu -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.recompute.itaipu'`.

- [x] **Step 3: Implementar el recálculo y la integración**

`recomputar` parsea con `csv.DictReader(delimiter=";")`, `datetime.fromisoformat`, suma MW por año, divide por 1000 (MW·h → GWh) y calcula `suministro_paraguay = 50hz - 50hz_br`. Cualquier fila inválida lanza `ValueError(f"fila {n}: {motivo}")`; `verificar_itaipu` la convierte en `no_ejecutado`. Tolerancia relativa 0.005 contra cada registro publicado; el año sale de `fecha_inicio[:4]`.

`connectors/itaipu/connector.py`: agregar `fetch_raw(url=None) -> bytes` y dejar `fetch` como `fetch_raw().decode("utf-8")`. `connectors/itaipu/run.py`:

```python
raw = connector.fetch_raw()
text = raw.decode("utf-8")
...
verificar_y_publicar("itaipu", records, OUT, contexto={"ons_csv": text},
                     fuentes=[evidencia_contenido(connector.CSV_URL, raw)])
```

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_recompute_itaipu -v` y `python -m unittest connectors.itaipu.tests.test_connector -v`
Expected: 5 tests OK y los tests del conector siguen OK.

- [x] **Step 5: Commit**

```bash
git add verification/ connectors/itaipu/
git commit -m "feat(verificacion): recalculo independiente de Itaipu e integracion"
```

---

## Fase 4 — Yacyretá

### Task 10: Contraste de Yacyretá (N3) e integración

**Files:**
- Create: `verification/fixtures/yacyreta_anuales.json`
- Create: `verification/recompute/yacyreta.py`
- Create: `verification/tests/test_recompute_yacyreta.py`
- Modify: `connectors/yacyreta/run.py`

**Interfaces:**
- Produces: `verificar_yacyreta(records, contexto) -> ResultadoRecompute` (`check="N3-contraste-yacyreta"`).

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_recompute_yacyreta.py
import unittest
from verification.recompute.yacyreta import verificar_yacyreta

def rec(año, valor):
    return {"id": f"yacyreta-generacion_total-{año}", "indicador": "generacion_total",
            "valor": valor, "fecha_inicio": f"{año}-01-01", "fecha_fin": f"{año}-12-31"}

class TestYacyreta(unittest.TestCase):
    def test_repo_coincide_con_fixture(self):
        import json
        d = json.load(open("www/datos/yacyreta-indicadores.json", encoding="utf-8"))
        r = verificar_yacyreta(d, {})
        self.assertEqual(r.discrepancias, [])
        self.assertIn("yacyreta-generacion_total-2019", r.cubiertos)

    def test_detecta_valor_alterado(self):
        r = verificar_yacyreta([rec(2019, 99.0)], {})
        self.assertEqual(r.discrepancias[0]["id"], "yacyreta-generacion_total-2019")
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_recompute_yacyreta -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.recompute.yacyreta'`.

- [x] **Step 3: Implementar el fixture, el módulo y la integración**

`yacyreta_anuales.json` con los totales documentados por año (GWh): 2016: 21627, 2017: 20827, 2018: 19470, 2019: 17281, 2020: 14857.292, 2021: 13372, 2022: 16130, 2023: 19916, 2024: 16071, 2025: 16103. Docstring: valores documentados en `research_yacyreta_complete/findings.md` y fuentes EBY/ABC citadas allí; es un contraste, no una re-extracción. Tolerancia relativa 0.005.

`connectors/yacyreta/run.py`: antes de escribir, `verificar_y_publicar("yacyreta", recs, OUT, fuentes=[evidencia_url(u) for u in sorted({r["url"] for r in recs if r.get("url")})])`.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_recompute_yacyreta -v` y `python -m unittest connectors.yacyreta.tests.test_extractor -v`
Expected: 2 tests OK y el extractor sigue OK.

- [x] **Step 5: Commit**

```bash
git add verification/ connectors/yacyreta/run.py
git commit -m "feat(verificacion): contraste N3 de Yacyreta e integracion"
```

---

## Fase 5 — Municipal y derivados

### Task 11: Recuento independiente de reclamos

**Files:**
- Create: `verification/recompute/reclamos.py`
- Create: `verification/tests/test_recompute_reclamos.py`

**Interfaces:**
- Produces: `verificar_reclamos(publicado: dict, contexto: dict) -> ResultadoRecompute` (`check="N3-recuento-reclamos"`); lee `contexto["local_sources"]` (carpeta con los 4 XLSX).

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_recompute_reclamos.py
import os, tempfile, unittest
from openpyxl import Workbook
from verification.recompute.reclamos import verificar_reclamos

FILES = ["1790948115_1_AO2023.xlsx", "1790948115_2_AO2024.xlsx",
         "1790948115_3_AO2025.xlsx", "1790948115_4_AO2026.xlsx"]

def escribir(d, nombre, pendientes, finalizados):
    wb = Workbook()
    for hoja, filas in (("PENDIENTES", pendientes), ("FINALIZADOS", finalizados)):
        ws = wb.create_sheet(hoja)
        ws.append(["Nro Reclamo", "Tipo de reclamo", "Dependencia", "Estado", "Barrio"])
        for i, estado in enumerate(filas, start=1):
            ws.append([i, "PODA", "AMBIENTAL", estado, "CENTRO"])
    wb.save(os.path.join(d, nombre))

class TestReclamos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = self.tmp.name
        escribir(d, FILES[0], ["PENDIENTE"] * 2, ["FINALIZADO"])
        for f in FILES[1:]:
            escribir(d, f, [], [])
        self.pub = {"kpis": {"total": 3, "pendientes": 2, "finalizados": 1, "tasa_resolucion": 33.3}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_recuento_coincide(self):
        r = verificar_reclamos(self.pub, {"local_sources": self.tmp.name})
        self.assertEqual(r.discrepancias, [])

    def test_detecta_total_distinto(self):
        self.pub["kpis"]["total"] = 4
        self.assertEqual(verificar_reclamos(self.pub, {"local_sources": self.tmp.name}).discrepancias[0]["campo"], "total")

    def test_sin_fuente_no_ejecutado(self):
        self.assertIsNotNone(verificar_reclamos(self.pub, {}).no_ejecutado)

    def test_falta_un_xlsx_no_ejecutado(self):
        os.remove(os.path.join(self.tmp.name, FILES[0]))
        self.assertIsNotNone(verificar_reclamos(self.pub, {"local_sources": self.tmp.name}).no_ejecutado)
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_recompute_reclamos -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.recompute.reclamos'`.

- [x] **Step 3: Implementar `reclamos.py`**

Implementación propia con `openpyxl.load_workbook(..., read_only=True)`, hojas `PENDIENTES`/`FINALIZADOS` (2025 usa `PENDIENTE`/`FINALIZADO`), columna `Nro Reclamo` no vacía como conteo. Compara `total`, `pendientes`, `finalizados` y `tasa_resolucion` (tolerancia 0.1). Cualquier archivo faltante o ilegible → `no_ejecutado` con el motivo; nunca excepción.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_recompute_reclamos -v`
Expected: 4 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): recuento independiente de reclamos"
```

---

### Task 12: Chequeos de objetos municipales y manifiestos locales

**Files:**
- Modify: `verification/checks.py` (agregar `chequeos_objeto`)
- Modify: `verification/cli.py` (`--local-sources`, `--write-manifest` para objetos)
- Create: `verification/tests/test_checks_objeto.py`
- Modify: `verification/tests/test_cli.py`

**Interfaces:**
- Produces: `chequeos_objeto(nombre: str, obj: dict) -> list[Hallazgo]`; CLI acepta `--local-sources PATH` y `--write-manifest`.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_checks_objeto.py
import json, unittest
from verification.checks import chequeos_objeto

class TestObjetos(unittest.TestCase):
    def test_datasets_reales_sin_fallas(self):
        for n in ["reclamos", "arbolado", "emergencia", "grafo"]:
            obj = json.load(open(f"www/datos/{n}.json", encoding="utf-8"))
            fallas = [h for h in chequeos_objeto(n, obj) if h.resultado == "falla"]
            self.assertEqual(fallas, [], n)

    def test_reclamos_total_incoherente(self):
        obj = json.load(open("www/datos/reclamos.json", encoding="utf-8"))
        obj["kpis"]["total"] += 1
        self.assertTrue(any(h.resultado == "falla" for h in chequeos_objeto("reclamos", obj)))

    def test_arbolado_total_incoherente(self):
        obj = json.load(open("www/datos/arbolado.json", encoding="utf-8"))
        obj["total_registros_arbolado"] += 1
        self.assertTrue(any(h.resultado == "falla" for h in chequeos_objeto("arbolado", obj)))

    def test_grafo_relacion_huerfana(self):
        obj = json.load(open("www/datos/grafo.json", encoding="utf-8"))
        obj["relaciones"][0]["destino"] = "inexistente"
        self.assertTrue(any("inexistente" in h.detalle for h in chequeos_objeto("grafo", obj)))
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_checks_objeto -v`
Expected: FAIL con `AttributeError: module 'verification.checks' has no attribute 'chequeos_objeto'`.

- [x] **Step 3: Implementar los chequeos y el flujo local**

Reglas exactas:
- `reclamos`: `_meta.registros == kpis.total`; `sum(por_estado[].total) == kpis.total`; `kpis.pendientes + finalizados + anulados <= total`; `|tasa - finalizados/total*100| <= 0.1`; `sum(por_anio[].total) == total`; cada `por_anio.total == pendientes+finalizados+anulados+otros`.
- `arbolado`: `total_registros_arbolado == sum(grupos[].total)`.
- `emergencia`: por dependencia y año con `cubierto` y `tasa` no nula: `|tasa - finalizados/(finalizados+pendientes)*100| <= 0.2`.
- `grafo`: ids de entidades únicos; cada `relaciones[].origen/destino` existe; cada referencia de entidad en `articulos` existe.

CLI: `--write-manifest` con `--dataset` escribe `data/verificacion/<dataset>.json` para objetos (hash + checks) y, para reclamos con `--local-sources`, corre `verificar_reclamos`. `--offline` ahora usa `chequeos_objeto` para los 4 objetos.

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest discover -s verification -t . -p "test_*.py"` y `python -m verification --offline`
Expected: suite completa OK y el comando sale 0.

- [x] **Step 5: Commit**

```bash
git add verification/
git commit -m "feat(verificacion): chequeos de objetos municipales y manifiestos locales"
```

---

### Task 13: Dataset derivado ANDE-MVP

**Files:**
- Create: `verification/derivados.py`
- Create: `verification/tests/test_derivados.py`
- Modify: `connectors/ande/run.py`

**Interfaces:**
- Produces: `verificar_derivado(nombre, out_path, origen_nombre, *, manifiesto_dir="data/verificacion") -> dict`; lanza `VerificacionError` si algún registro no existe en el origen o difiere en valor/unidad/fechas.

- [x] **Step 1: Escribir el test que falla**

```python
# verification/tests/test_derivados.py
import json, os, tempfile, unittest
from verification.derivados import verificar_derivado
from verification.pipeline import VerificacionError

class TestDerivados(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = self.tmp.name
        self.origen = os.path.join(d, "origen.json")
        self.out = os.path.join(d, "derivado.json")
        json.dump([{"id": "a", "valor": 1.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}],
                  open(self.origen, "w"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_subconjunto_valido(self):
        json.dump([{"id": "a", "valor": 1.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}], open(self.out, "w"))
        m = verificar_derivado("derivado", self.out, "origen", manifiesto_dir=self.tmp.name,
                               origen_path=self.origen)
        self.assertEqual(m["resumen"]["registros"], 1)

    def test_valor_distinto_falla(self):
        json.dump([{"id": "a", "valor": 2.0, "unidad": "GWh", "fecha_inicio": "2025-01-01",
                    "fecha_fin": "2025-12-31", "estado_verificacion": "verificado"}], open(self.out, "w"))
        with self.assertRaises(VerificacionError):
            verificar_derivado("derivado", self.out, "origen", manifiesto_dir=self.tmp.name,
                               origen_path=self.origen)
```

- [x] **Step 2: Ejecutar y verificar que falla**

Run: `python -m unittest verification.tests.test_derivados -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'verification.derivados'`.

- [x] **Step 3: Implementar `derivados.py` e integrar en ANDE**

`verificar_derivado` recibe `origen_path` opcional (default: `DATASETS[origen_nombre].ruta`), compara por `id` los campos `valor`, `unidad`, `fecha_inicio`, `fecha_fin` y escribe un manifiesto con `derivado_de` y el hash del origen. En `connectors/ande/run.py`, tras publicar ANDE:

```python
if mvp:
    mvp_recs = _filter_mvp(recs)
    connector.store(mvp_recs, OUT_MVP)
    verificar_derivado("ande-mvp", OUT_MVP, "ande")
```

(La lista `recs` ya tiene los estados asignados por el pipeline.)

- [x] **Step 4: Ejecutar y verificar que pasa**

Run: `python -m unittest verification.tests.test_derivados -v`
Expected: 2 tests OK.

- [x] **Step 5: Commit**

```bash
git add verification/ connectors/ande/run.py
git commit -m "feat(verificacion): dataset derivado ANDE-MVP"
```

---

## Fase 6 — CI

### Task 14: Compuertas en workflows y auditoría semanal

**Files:**
- Modify: `.github/workflows/actualizar-ande.yml`
- Modify: `.github/workflows/actualizar-itaipu.yml`
- Modify: `.github/workflows/actualizar-yacyreta.yml`
- Modify: `.github/workflows/deploy-pages.yml`
- Create: `.github/workflows/auditar-datos.yml`

**Interfaces:**
- Consumes: CLI `python -m verification` (Tasks 2–13).

- [x] **Step 1: Verificar localmente los comandos que correrá CI**

Run: `python -m unittest discover -s connectors -t . -p "test_*.py"` y `python -m unittest discover -s verification -t . -p "test_*.py"` y `python -m verification --offline`
Expected: las tres suites OK, salida 0. (Los manifests de los 8 datasets deben existir o el chequeo offline emite `no_ejecutado`.)

- [x] **Step 2: Editar los workflows**

En cada `actualizar-*.yml`, reemplazar la lista parcial de tests por:
```yaml
      - name: Ejecutar tests
        run: |
          python -m unittest discover -s connectors -t . -p "test_*.py"
          python -m unittest discover -s verification -t . -p "test_*.py"
```
y agregar los manifiestos al `git add` (p. ej. `data/verificacion/itaipu.json`). El conector ya falla si la verificación falla, así que un exit ≠ 0 detiene el job antes del commit.

En `deploy-pages.yml`, tras el checkout del job `build`:
```yaml
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Compuerta de verificación offline
        run: |
          python -m unittest discover -s verification -t . -p "test_*.py"
          python -m verification --offline
```

Crear `auditar-datos.yml`: `cron: "0 8 * * 1"` + `workflow_dispatch`; instala `pdfplumber`; corre `python -m verification` (todos los datasets; los municipales quedan `no_ejecutado` por fuentes locales); sube `data/verificacion/` como artefacto con `actions/upload-artifact@v4` y `if: always()`.

- [x] **Step 3: Validar sintaxis YAML**

Run: `python -c "import yaml,glob; [yaml.safe_load(open(p, encoding='utf-8')) for p in glob.glob('.github/workflows/*.yml')]; print('ok')"`
Expected: `ok`.

- [x] **Step 4: Commit**

```bash
git add .github/workflows/
git commit -m "ci: compuertas de verificacion y auditoria semanal"
```

---

## Fase 7 — Documentación y cierre

### Task 15: Documentación del sistema

**Files:**
- Create: `verification/README.md`
- Modify: `README.md`
- Modify: `docs/fuentes/ande-data-map.md` (nota de la brecha consumo facturado vs consumo SIN)

- [x] **Step 1: Escribir `verification/README.md`**

Secciones: qué verifica cada nivel; estados y prioridad; política de fallas (§5.7 del spec); cómo correr (`python -m verification`, `--offline`, `--dataset`, `--local-sources`, `--write-manifest`); excepciones conocidas en `conocidos.json`; cómo regenerar manifiestos locales; limitación de CI para municipales.

- [x] **Step 2: Actualizar `README.md` y el data map**

En `README.md`, agregar a Arquitectura: `verification/` y `data/verificacion/`; una sección corta "Verificación" con el comando y el principio fail-closed. En `docs/fuentes/ande-data-map.md`, agregar una brecha: el total de consumo del SIN (29.418,538 GWh) incluye pérdidas, mientras que la suma por categoría es energía facturada (21.919,31 GWh sin exportación + alumbrado); no son comparables directamente.

- [x] **Step 3: Verificación final completa**

Run: `python -m unittest discover -s connectors -t . -p "test_*.py"` y `python -m unittest discover -s verification -t . -p "test_*.py"` y `python -m verification --offline`
Expected: todo OK.

- [x] **Step 4: Commit**

```bash
git add verification/README.md README.md docs/fuentes/ande-data-map.md
git commit -m "docs: documentar el sistema de verificacion"
```

---

## Autorevisión del plan

- **Cobertura del spec:** N1 (Tasks 1–2), N2 (Task 5), N3 ANDE/Itaipú/Yacyretá/reclamos (Tasks 6, 9, 10, 11), N4 (Task 7), estados (Task 3), manifiesto y offline (Task 4), pipeline y conectores (Tasks 8–10, 13), municipales (Tasks 11–12), CI (Task 14), documentación (Task 15). Sin tareas huérfanas.
- **Tipos consistentes:** `Hallazgo`, `ResultadoRecompute`, `DatasetSpec`, `verificar_y_publicar` y `VerificacionError` se definen una vez y se reutilizan con la misma firma.
- **Foco de revisión:** valor alterado (Tasks 4, 9), fuente caída (Task 7), CSV incompleto/malformado (Task 9), unidad/solapamiento (Task 1), manifiesto desactualizado (Tasks 4, 14).
- **Proporción:** el plan define decisiones e interfaces; los cuerpos de código quedan en manos del implementador salvo los tests, que fijan los valores exactos del spec.
