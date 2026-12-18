# Diseño: verificación operativa de los datos publicados

**Fecha:** 2026-12-18
**Estado:** Propuesto (pendiente de aprobación)
**Plan maestro:** `MUCHOTEXTO DATA - DOCUMENTO MAESTRO.md` §10–§14, §19–§24 (local, no versionado)
**Enfoque elegido:** Opción 2 — verificación independiente + evidencia

---

## 1. Problema

La documentación define un modelo de verificación (proveniencia, estados, validación
automática, registro de cambios, separación dato/cálculo/interpretación), pero hoy está
implementado solo en parte:

- `estado_verificacion` no se calcula: ANDE tiene los 75 registros en `requiere_revision`
  por una única falla de invariante que se propaga a todos; Itaipú tiene los 135 en
  `extraido`; Yacyretá tiene 11 `verificado` (curados) y 3 `extraido`.
- Los invariantes solo corren en `connectors/ande/run.py`, y si fallan **avisa y publica
  igual**. Itaipú y Yacyretá nunca ejecutan validadores al publicar.
- No existe una verificación independiente sistemática: `scripts/verificar_conteos.py`
  recalcula los reclamos municipales, pero es manual y solo para un dataset.
- Los workflows de datos corren tests parciales y `deploy-pages` publica sin compuerta.

## 2. Objetivo

Que **todo dato publicado en `www/datos/` haya pasado controles automáticos demostrables**
y que una falla **impida publicar datos nuevos sin romper el sitio**: la última versión
buena sigue en línea.

## 3. Goals

- Un paquete `verification/` con implementación independiente de los conectores, ejecutable
  localmente y en CI: `python -m verification`.
- Checks en cuatro niveles (ver §5) sobre los 8 datasets publicados.
- `estado_verificacion` calculado por registro, con motivo trazable en un manifiesto.
- Manifiesto de evidencia versionado por dataset en `data/verificacion/`.
- Compuertas en CI: workflows de actualización y deploy.
- Suite de tests propia del verificador (TDD).
- Sin cambios en el esquema público de los JSON más allá de completar
  `estado_verificacion` (campo ya previsto por el maestro §9).

## 4. Non-goals / anti-goals

**No entra en este alcance:**
- Revisión manual con firma por registro y cola de revisión (opción 3).
- Página pública de metodología con estado por registro.
- Archivo de los documentos fuente completos (solo hashes y metadatos).
- Verificación en CI de los XLSX municipales: la fuente vive fuera del repo; se verifica
  localmente y se documenta la limitación.
- Reescribir extractores de los conectores.

**Sería un fracaso si:**
- Se rompe la actualización diaria de Itaipú.
- Se publica un número que falló un control.
- La "verificación" reejecuta el mismo código del conector y da falsa seguridad.
- El repo se llena de logs diarios.

## 5. Diseño

### 5.1 Niveles de verificación

| Nivel | Nombre | Qué comprueba |
|---|---|---|
| N1 | Estructura | Campos obligatorios, `valor` numérico, unidades admitidas por familia de indicador, fechas ISO válidas y `fecha_inicio <= fecha_fin`, `id` único, sin duplicados, sin períodos superpuestos del mismo indicador, `fuente`/`url`/`metodo_extraccion`/`fecha_extraccion` presentes. |
| N2 | Invariantes | Aritmética por entidad y período, con implementación propia (no importa `connectors.*`): pérdidas distribución+transmisión=total; suma de categorías vs totales de consumo/clientes (con tolerancia documentada); Itaipú 50 Hz+60 Hz=total y PY+BR=total; Yacyretá AR+PY=total. |
| N3 | Recálculo independiente | Segunda implementación desde la fuente: Itaipú completa (CSV ONS → agregado anual → GWh → comparación de los 135 registros); ANDE por valores oficiales contrastados del data map (BAGP 2025 y Pliego 21); Yacyretá contra los valores anuales documentados en `research_yacyreta_complete/`; reclamos municipales por recuento independiente de los XLSX (solo local). |
| N4 | Evidencia de fuente | URL alcanzable (HTTP 200), fecha de obtención y `sha256` del contenido descargado, registrados en el manifiesto. Para fuentes locales: nombre de archivo y hash (sin rutas absolutas del usuario). N4 es evidencia, no compuerta: por sí solo nunca bloquea (ver §5.7). |

### 5.2 Estados por registro

Se completa el campo existente `estado_verificacion` (maestro §11):

| Estado | Condición |
|---|---|
| `verificado` | N1 y N2 (si aplica) OK y N3 coincide. |
| `revisado` | Registro curado manual (`metodo_extraccion=extraccion_manual`) con N1 OK, sin N3 disponible. |
| `extraido` | N1 OK, sin N2 aplicable ni N3 disponible. |
| `requiere_revision` | Falla cualquier check N1/N2. |
| `en_conflicto` | N3 discrepa de lo publicado. |
| `obsoleto` | Reservado; no se asigna en esta etapa. |

El estado por registro se escribe en el JSON publicado; los motivos van al manifiesto,
indexados por `id`, para no inflar el esquema público.

### 5.3 Manifiesto de evidencia

`data/verificacion/<dataset>.json`, versionado junto con los datos que describe:

```json
{
  "dataset": "www/datos/itaipu-indicadores.json",
  "sha256_dato": "…",
  "verificado_en": "2026-12-18T09:00:00Z",
  "herramienta": "verification 0.1.0",
  "fuentes": [
    {"url": "https://ons-aws-prod-opendata.s3.amazonaws.com/...", "obtenido_en": "…", "sha256": "…", "http": 200}
  ],
  "checks": [
    {"id": "N1-schema", "nivel": "N1", "resultado": "ok", "detalle": "135 registros"},
    {"id": "N3-recalculo-itaipu", "nivel": "N3", "resultado": "ok", "detalle": "135/135 coinciden"}
  ],
  "resumen": {"registros": 135, "estados": {"verificado": 135}},
  "motivos": {}
}
```

`sha256_dato` es el sha256 del contenido JSON canónico del archivo publicado
(claves ordenadas, sin espacios), de modo que no depende de la indentación ni
del fin de línea con que se haya guardado.

Regla de ruido: el manifiesto se commitea **solo cuando cambia el JSON publicado** o
cambia el resultado de verificación. Los detalles de cada corrida van a stdout/artefacto de
CI, no al repo.

### 5.4 Flujo de publicación (fail-closed)

En cada `connectors/*/run.py`:

1. Construir registros en memoria.
2. Verificar (N1–N4 según dataset).
3. Asignar estados por registro.
4. Si hay `requiere_revision` o `en_conflicto`: **no sobrescribir** el JSON publicado, escribir
   el manifiesto fallido en un directorio temporal, exit code 1. El sitio conserva la última
   versión buena.
5. Si todo pasa: escribir JSON + manifiesto y exit 0.

Excepción controlada: una falla conocida y documentada puede degradarse a advertencia solo
con una entrada explícita en `verification/conocidos.json` (revisada en git, con motivo y
fecha). Por defecto, toda falla bloquea.

### 5.5 Estructura del paquete

```
verification/
  __init__.py
  cli.py              # python -m verification [--dataset X] [--offline] [--fuentes-itaipu ...]
  datasets.py         # registro de datasets: ruta, entidad, verificadores aplicables
  checks.py           # N1 estructural
  invariantes.py      # N2 (implementación independiente)
  recompute/
    itaipu.py         # N3 desde ONS
    ande.py           # N3 contra valores oficiales del data map
    yacyreta.py       # N3 contra fixture anual documentado
    reclamos.py       # N3 recuento XLSX (local)
  fuentes.py          # N4 descarga/hash/HTTP
  estados.py          # asignación de estado por registro
  manifiesto.py      # lectura/escritura y chequeo offline manifiesto vs dato
  conocidos.json      # excepciones explícitas
  tests/              # suite propia
```

`--offline` valida estructura, invariantes, manifiesto contra el hash del dato publicado y
estados, sin descargar fuentes: es lo que corre en deploy. La verificación N1–N3 en línea
corre en los workflows de actualización y en una auditoría semanal; la evidencia N4 se
registra en cada corrida de conector con los bytes realmente descargados.

### 5.6 Cobertura por dataset

| Dataset | N1 | N2 | N3 | N4 |
|---|---|---|---|---|
| `ande-indicadores.json` (75) | sí | sí | valores oficiales del data map | sí (PDFs) |
| `ande-indicadores-mvp.json` (10) | sí | hereda | hereda de ANDE | hereda |
| `itaipu-indicadores.json` (135) | sí | sí | recálculo completo ONS | sí (CSV) |
| `yacyreta-indicadores.json` (14) | sí | sí | fixture anual documentado | sí (URLs EBY) |
| `reclamos.json` | sí | sumas internas | recuento XLSX (local) | local |
| `arbolado.json` | sí | sumas internas | no | local |
| `emergencia.json` | sí | sumas internas | no | local |
| `grafo.json` | sí | integridad referencial | no | no |

### 5.7 Política de fallas y checks no ejecutados

| Situación | Efecto | ¿Bloquea publicación? |
|---|---|---|
| Falla N1 o N2 | Registro `requiere_revision` con motivo | Sí |
| N3 discrepa | Registro `en_conflicto` con motivo | Sí |
| N3 no se puede ejecutar (fuente caída, timeout, 403) | Check `no_ejecutado` con motivo; el registro conserva el máximo estado demostrado por los checks que sí corrieron (nunca se asciende) | No |
| N4: URL inalcanzable o hash distinto | Se registra en el manifiesto de la corrida del conector como evidencia; la auditoría semanal no vuelve a consultar las URLs | No |

Fundamento: una caída transitoria de un sitio oficial no debe detener las actualizaciones ni marcar datos correctos como dudosos; pero tampoco puede convertir un dato en `verificado` sin evidencia. Un hash distinto indica que la fuente cambió, no que el dato publicado sea incorrecto: se reporta para revisión, no se bloquea.

### 5.8 Alcance por workflow

- Cada workflow de actualización verifica **solo su dataset** con fuentes (Itaipú diario no descarga PDFs de ANDE ni scrapea EBY).
- La auditoría semanal verifica **todos** los datasets con fuentes disponibles.
- `deploy-pages` corre `--offline`: estructura, invariantes, estados y coincidencia manifiesto ↔ JSON publicado (sin descargas).

### 5.9 Manifiestos de datasets locales

Los datasets municipales no se pueden recalcular en CI (los XLSX viven fuera del repo). Se generan localmente con:

```
python -m verification --dataset reclamos --local-sources "C:\...\Reclamos Municipalidad" --write-manifest
```

El manifiesto se commitea con el JSON regenerado. `--offline` exige que todo manifiesto existente coincida con su JSON: si se regenera un dataset y el manifiesto queda desactualizado, el deploy falla de forma visible; si el manifiesto falta, el dataset queda `no_ejecutado` y no bloquea (por diseño, para no frenar el bootstrap ni las corridas de conectores). Nunca deja el sitio roto. Para `grafo.json` (editado a mano) aplica el mismo flujo. El `sha256_dato` del manifiesto es el sha256 del contenido JSON canónico, independiente de la indentación y del fin de línea del archivo.

## 6. Enfoques considerados

- **A. Endurecer el pipeline existente:** compuertas + estados usando los validadores actuales. Rápido, pero no es independiente y no produce evidencia.
- **B. Capa de verificación independiente + manifiesto (elegida):** cierra el hueco real ("contrastada con la fuente oficial") sin montar procesos manuales. Costo medio.
- **C. Sistema auditable completo:** agrega revisión manual firmada, obsolescencia y UI pública. Se descarta por ahora: depende de trabajo humano continuo que todavía no existe.

## 7. Fases (cada una deja el sistema funcionando)

1. **Base sin compuerta:** paquete, N1, estados, manifiesto, CLI offline, tests. Informe de línea base de los 8 datasets.
2. **Invariantes + ANDE:** N2 independiente, investigar y resolver la discrepancia de consumo (21.919 vs 29.418 GWh), estados por registro, compuerta ANDE.
3. **Itaipú:** N3 recálculo completo ONS, compuerta y manifiesto.
4. **Yacyretá:** N2 + fixture anual, compuerta.
5. **Municipal:** recuento de reclamos integrado; N1/N2 para arbolado, emergencia y grafo.
6. **CI:** workflows de actualización con suite completa, deploy con `--offline`, auditoría semanal en línea (N1–N3).
7. **Documentación:** `verification/README.md`, actualización del README principal y del estado del maestro local.

## 8. Decisiones tomadas (a corregir si no acordás)

- **Fail-closed** para datos nuevos; el sitio nunca queda vacío ni roto (sigue la última versión buena).
- **N4 no bloquea** y un check que no puede ejecutarse nunca asciende el estado de un registro (ver §5.7). Confirmar con el responsable si prefiere bloqueo estricto ante fuente inalcanzable.
- Cada workflow de actualización verifica solo su dataset; la auditoría semanal verifica todos (ver §5.8).
- Manifiestos en `data/verificacion/`, no logs diarios.
- Sin cambios de UI ni esquema público (solo se completa `estado_verificacion`).
- La independencia es real: `verification/` no importa `connectors/`.
- Los municipales se verifican localmente; en CI solo estructura e integridad interna.

## 9. Lo que queda al constructor

- Tolerancias exactas por indicador y tratamiento de cada discrepancia de fuente.
- Estrategia fina para Yacyretá si el fixture anual no cubre todos los años.
- Manejo de concurrencia de workflows y de artefactos de CI.
- Resolución de la discrepancia conocida de consumo ANDE (puede ser brecha de la fuente y quedar como check informativo justificado).

## 10. Criterios de aceptación

- `python -m verification` pasa sobre los 8 datasets (en línea; `reclamos` requiere `--local-sources`). Los manifiestos de los datasets de registros los generan y commitean los conectores al publicar; los municipales se generan con `--write-manifest`.
- Un valor alterado a mano en un JSON publicado hace fallar la verificación (test de mutación).
- Un fallo de invariante impide que el conector sobrescriba el JSON (test con store simulado).
- `deploy-pages` no publica si los tests o la verificación offline fallan.
- Los workflows de actualización quedan verdes y sin commits diarios extra.
- ANDE deja de tener 75 registros en `requiere_revision` sin motivo: cada estado tiene causa individual.
