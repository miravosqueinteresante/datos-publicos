# Verification — MuchoTexto Data

Sistema independiente de verificación de los datos publicados en `www/datos/`.
No importa `connectors/`: las reglas se implementan de nuevo acá y cada dataset
se registra en `datasets.py` (ruta, formato, invariantes, recálculo).

El diseño completo está en
[`docs/superpowers/specs/2026-12-18-verificacion-datos-design.md`](../docs/superpowers/specs/2026-12-18-verificacion-datos-design.md).

## Qué verifica cada nivel

| Nivel | Nombre | Qué comprueba |
|---|---|---|
| **N1** | Estructura | Schema del maestro §9, `valor` numérico, unidad y estado conocidos, fechas ISO válidas, `fecha_inicio <= fecha_fin`, `id` único, sin duplicados ni períodos superpuestos del mismo indicador. En los objetos municipales: sumas internas (reclamos, arbolado, emergencia) e integridad referencial (grafo). |
| **N2** | Invariantes | Aritmética entre registros de la misma fuente, sin volver a la fuente: pérdidas distribución + transmisión = total, suma de clientes por categoría vs total, fracción no facturada del consumo vs pérdidas totales, Itaipú 50 Hz + 60 Hz = total y PY + BR = total, Yacyretá AR + PY = total. Cada regla se evalúa por año y solo cuando el grupo está completo. |
| **N3** | Recálculo independiente | Segunda implementación desde la fuente: Itaipú contra el CSV del ONS, ANDE contra los valores oficiales del data map (fixture), Yacyretá contra los totales anuales documentados (fixture) y reclamos contra el recuento de los XLSX locales. |
| **N4** | Evidencia de fuente | URL alcanzable, fecha de obtención y `sha256` del contenido. Se registra en el manifiesto de cada corrida de conector; la auditoría semanal no la re-verifica y **por sí sola nunca bloquea**. |

## Estados y prioridad

Cada registro recibe el estado más alto que justifique la evidencia:

1. `requiere_revision` — falla N1 o N2.
2. `en_conflicto` — discrepancia N3.
3. `verificado` — cubierto por N3.
4. `revisado` — `metodo_extraccion = extraccion_manual`, sin N3 disponible.
5. `extraido` — N1 OK, sin N2 aplicable ni N3 disponible.

`obsoleto` está reservado y no se asigna. Los hallazgos N4 y los recálculos no
ejecutados **nunca** cambian el estado de un registro.

## Política de fallas (§5.7)

| Situación | Efecto | ¿Bloquea? |
|---|---|---|
| Falla N1 o N2 | Registro `requiere_revision` con motivo | Sí |
| N3 discrepa | Registro `en_conflicto` con motivo | Sí |
| N3 no se puede ejecutar (fuente caída, timeout, 403) | Check `no_ejecutado`; el registro conserva el máximo estado demostrado (nunca se asciende) | No |
| N4 inalcanzable o hash distinto | Se registra como evidencia en el manifiesto de la corrida del conector; la auditoría semanal no vuelve a consultar las URLs | No |

El pipeline es **fail-closed**: si hay una falla no exceptuada o una discrepancia
N3 no sobrescribe el JSON publicado (el sitio conserva la última versión buena)
y no escribe el manifiesto. `deploy-pages` corre `--offline`: si un manifiesto
no coincide con su JSON, no se publica.

`sha256_dato` es el sha256 del contenido JSON canónico del archivo publicado
(claves ordenadas, sin espacios), así que no depende de la indentación ni del
fin de línea con que git lo haya guardado.

## Cómo correr

Desde la raíz del repositorio:

```bash
# Dependencias de los tests y del recuento local de reclamos
pip install -r verification/requirements.txt

# Auditoría en línea (N1 + N2 de cada dataset y N3 disponibles)
python -m verification

# Sin descargar fuentes (lo que corre en deploy)
python -m verification --offline

# Un solo dataset
python -m verification --dataset itaipu

# Recuento N3 de reclamos con la carpeta local de XLSX
python -m verification --dataset reclamos --local-sources "C:\ruta\Reclamos Municipalidad"

# Escribir el manifiesto de un objeto municipal
python -m verification --dataset grafo --write-manifest
```

- `python -m verification`: recorre los 8 datasets registrados. Itaipú intenta
  descargar el CSV del ONS; una falla de red queda `no_ejecutado`, nunca una traza.
  Reclamos solo ejecuta N3 si se pasa `--local-sources`.
- `--offline`: no descarga nada ni ejecuta N3. Los datasets de registros pasan
  por N1 y N2; los objetos municipales, por sus sumas internas e integridad
  referencial; y en todos los casos se contrasta el manifiesto local con el JSON
  (ausente = `no_ejecutado`, que no bloquea; hash del contenido JSON canónico o
  resumen distintos = `falla`).
- `--write-manifest`: requiere `--dataset` y solo aplica a datasets de objeto.
  Si hay fallas no escribe nada.
- Códigos de salida: `0` ok, `1` falla bloqueante, `2` uso inválido.

## Excepciones conocidas

`conocidos.json` permite degradar una falla documentada a advertencia:

```json
{"excepciones": [
  {"dataset": "ande", "check": "N2-consumo", "motivo": "...", "fecha": "2026-12-18"}
]}
```

Una entrada solo aplica si nombra dataset, check, motivo y fecha. No cubre
discrepancias N3 ni borra el motivo del registro, que igual queda marcado para
revisión. Hoy la lista está vacía: por defecto, toda falla bloquea.

## Regenerar manifiestos locales

Los manifiestos viven en `data/verificacion/<dataset>.json` y se versionan junto
con el JSON que describen. Cuando se regenera un dataset municipal (o se edita
`grafo.json` a mano) hay que regenerar su manifiesto:

```bash
python -m verification --dataset reclamos --local-sources "C:\ruta\XLSX" --write-manifest
python -m verification --dataset arbolado --write-manifest
python -m verification --dataset emergencia --write-manifest
python -m verification --dataset grafo --write-manifest
```

El manifiesto se commitea con el JSON regenerado. Si se olvida, `--offline` lo
reporta como `no_ejecutado` y **no bloquea**; lo que sí falla es un manifiesto
desactualizado (hash del contenido JSON canónico o resumen que no coinciden con
el JSON), de forma visible:
no se publican datos con evidencia vieja y el sitio no se rompe.

Hoy existen los manifiestos de los 4 objetos municipales (`reclamos`,
`arbolado`, `emergencia`, `grafo`). Los de los datasets de registros (`ande`,
`ande-mvp`, `itaipu`, `yacyreta`) los produce y commitea cada corrida de su
conector en CI.

## Limitación de CI para municipales

Los XLSX de reclamos viven fuera del repositorio, así que en CI no se puede
re-ejecutar el recuento N3. Para los datasets municipales, en CI solo corren la
estructura N1, las sumas internas e integridad referencial y el contraste
manifiesto ↔ JSON con `--offline`; la auditoría semanal corre en línea N2/N3 de
los datasets de energía (ANDE, Itaipú, Yacyretá). El recuento independiente de
reclamos se corre localmente y su resultado queda en el manifiesto commiteado.

## Tests

```bash
python -m unittest discover -s verification -t . -p "test_*.py"
```
