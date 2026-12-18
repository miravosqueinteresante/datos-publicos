# Yacyretá — Investigación generación histórica 2000-2025

Fecha: 2026-09-02 — fuentes verificadas con web_search + web_fetch + pdfplumber + CAMMESA CSV

## TL;DR

- **EBY no tiene informes anuales completos 2019-2024 en su web.** Solo hay 2 URLs indexadas para `?s=informe+de+produccion+anual`: 2019 y 2020. No existen páginas 2021-2025; la serie mensual en `generacion-de-energia/` solo lista noviembre 2023.
- **Serie 2013-2023 completa sí existe en ABC Color (Juan José Encina, datos EBY Paraguay):** 2016 máx histórico 21.627 GWh, 2021 mín 13.372 GWh, 2023 19.916 GWh. Es hoy la mejor fuente secundaria para completar 2000-2025.
- **PDF `YacyretaEnergiasMensualesDesdePuestaenMarcha.pdf` SÍ es extraíble** con pdfplumber (no es 100% escaneado), pero es imagen+texto solapado, tablas rotas; extracción directa falla sin OCR/parseo a mano. Contiene 1994-2012 con totales anuales + gráfico. Útil como respaldo, no como fuente primaria automatizable.
- **CAMMESA (datos.gob.ar) SÍ tiene Yacyretá mensual 2012-2023 pero solo SADI (parte argentina)**, no total binacional. Código `central=YACYHI`. Útil para validar, no para total.
- **Curados actuales (curados.py) solo 2025 16.103 GWh debe ampliarse** con tabla abajo. 2024 aún sin cierre oficial; estimación ~15.500 GWh (ver brecha).

---

## 1) Búsqueda eby.gov.py — `?s=informe+de+produccion+anual` + sitemap

**Búsqueda site:eby.gov.py (web_search):**
- 2 únicos resultados con contenido anual:
  - `https://www.eby.gov.py/informe-de-produccion-anual-de-la-central-hidroelectrica-yacyreta/` (2020) → 15.039.934 MWh bruta / 14.857.292 MWh neta (SINP 1.664 / SADI 13.192). Confirmado vía web_fetch.
  - `https://www.eby.gov.py/informe-sobre-generacion-de-energia-de-yacyreta/` (2019) → 17.281 GWh en 2019 (1.203 ANDE + 16.078 EBISA). web_fetch confirma.
- `https://www.eby.gov.py/?s=informe+de+produccion+anual` indexa solo esos 2 + un informe presidencial 2020 (Aña Cuá), nada para 2021-2024.
- `https://www.eby.gov.py/generacion-de-energia/` lista archivos PDF y solo un link mensual "Noviembre 2023". No hay serie anual navegable; sitemap implícito vacío.
- Mensuales 2023 sí existen dispersos (`/datos-oficiales-sobre-generacion-de-yacyreta-en-julio/` etc.) pero sin annual rollup.

**Conclusión:** EBY dejó de publicar "informe de producción anual" después de 2020 (coincide con nota ABC 2019: "web argentina congelada en junio"). Para 2021-2024 hay que usar fuente secundaria EBY-Paraguay vía ABC/EN.

## 2) PDF `YacyretaEnergiasMensualesDesdePuestaenMarcha.pdf` — extractabilidad

- URL: `https://www.eby.gov.py/wp-content/uploads/2019/12/YacyretaEnergiasMensualesDesdePuestaenMarcha.pdf` (1.096.506 bytes, 3 páginas)
- Test pdfplumber 0.11.10 (python):
  - `pages=3`, `extract_text()` devuelve ~3k chars por página, con filas tipo `1994 826 55,808...` y `1995 82,725...` + `Anual`.
  - `extract_tables()` devuelve 1-2 tablas por página pero rotas (32x22, 50x28) con `None` y texto colado por gráficos superpuestos (eje MWh vs barras). Encoding `MWh` con `�` pero legible.
  - Veredicto: **no es PDF escaneado puro**, es vectorial con gráfico encima de tabla → `extract_text` + regex puede sacar anuales, pero `extract_tables` no sirve directo. Requiere parser custom (buscar línea `Anual` + flotantes) o Tabula/OCR para calidad.

**Si se quiere usar:** parsear `extract_text` con regex `r"^(\d{4})\s+([\d,\.\s]+)\s+(\d{4})\s+([\d\.]+)"` — estimado 2-3h de trabajo. Datos llegan solo hasta 2012-06 (fecha del PDF). No cubre 2013-2025, así que no resuelve el pedido completo.

Archivos hermanos en misma carpeta (también descargables): `YacyretaCaudalesDesdeInicioOperacion.pdf`, `YacyretaCotaPosadas-EncarnacionDesdeInicioOperacion.pdf`, `YacyretaPotenciasMediasMensualesDesdePuestaenMarcha.pdf` — mismo formato.

## 3) CAMMESA / datos.gob.ar — alternativa histórica

Datasets:
- `http://datos.energia.gob.ar/dataset/2b4dfee6-6fca-4e4d-9611-a12d65cd4aa8/resource/6fb4550a.../generacin-histrica.csv` (12.150.073 bytes)
- `.../7da95282.../generacin-ltimos-aos.csv` (3.772.558 bytes)
- Portal: `https://datos.gob.ar/es/dataset/energia-datos-compania-administradora-mercado-mayorista-electrico-sa-cammesa`

Campos: `anio,mes,maquina,central,agente,agente_descripcion,generacion_neta_MWh,...`

Filtro `central=YACYHI` / `maquina=YACYHI` / `agente=YACYRETG`:
- Cobertura 2012-01 a 2020-12 (archivo histórico truncado en `datos.energia.gob.ar`, no incluye 2021-2025 en este espejo; en CAMMESAweb `BASE_INFORME_MENSUAL_2026-07` sí continúa pero requiere descarga manual de `cammesaweb.cammesa.com/informe-sintesis-mensual`).
- Valores son **solo SADI** (Energía entregada a Argentina, no total EBY). Comprobado: CAMMESA 2019 16.077 GWh vs EBY total 17.281 GWh vs EBY SADI 16.078 GWh → match SADI.
- Agregación anual (histórico):
  - 2012 17.540,8 | 2013 17.758,1 | 2014 18.501,8 | 2015 17.331,4 | 2016 19.217,7 | 2017 19.591,1 | 2018 18.993,3 | 2019 16.077,8 | 2020 2.776,3 (trunco, solo ene-feb en archivo espejo)
- `generacion-ltimos-aos.csv` replica 2017-2020 idem, confirma truncamiento.

**Uso:** validar SADI, no sirve como total binacional 2000-2025 sin complementar con SINP (ANDE). Para serie completa, mejor EBY total + ANDE/SADI split de ABC.

También disponible en `datos.energia.gob.ar`: `balance.csv`, `disponibilidad-por-central.csv` — no aportan Yacyretá histórico mensual.

## 4) Serie histórica reconstruida 2000-2025 (curada)

Fuentes cruzadas:
- **EBY directo:** 2019 (17.281 GWh), 2020 (14.857 neta / 15.039 bruta) — web_fetch.
- **ABC 2024-02-25 (Encina / EBY Paraguay, 440.566 GWh acumulado 1994-2023):** 2016 21.627 (máx), 2021 13.372 (mín 2013-2023), 2023 19.916 (19.918 en variante 2024-12), rango 2013-2018 ~20.000. Gráfico histórico 1994-2023 disponible en ABC (no extraído).
- **Detalles 2018-2023 (ABC):** 2018 cedida 9.258 GWh; SINP 2015 2.607, 2018 477, 2021 2.314 (17,3%), 2022 1.998, 2023 1.884.
- **2010-2012:** Página12 2011-01-05 → 2010 19.657 GWh (+19% vs 2009); Diariocrítico 2013-01-02 → 2012 20.091,2 GWh (récord hasta entonces, SADI 17.540 / SINP 2.550).
- **2022 mensual récord (EBY):** octubre 2022 2.054.737 MWh (1.969 SADI + 85 SINP) — noticia Economis/SomosPymes 2023-01-20.
- **2025 curado actual:** 20.000 GWh bruta (La Tribuna 2026-01-29, "Yacyretá 20.000 GWh, noviembre >2.000.000 MWh") y curados.py 16.103 GWh — discrepancia por definir si bruta vs neta/SADI.

| Año | Total GWh | SADI GWh | SINP GWh | Fuente | Nota |
|-----|-----------|----------|----------|--------|------|
| 2010 | 19.657 | 17.34* | 2.31* | Página12/EBY | 88,4% AR / 11,6% PY |
| 2011 | 20.866 | 18.691 | 2.174 | PDF EBY (Anual 2011) | Máx proyecto 19.800 superado |
| 2012 | 20.091 | 17.540 | 2.550 | Diariocrítico/EBY + CAMMESA | |
| 2013 | ~20.000 | 17.758 | ~2.2 | ABC ("en torno 20k 2013-2018") + CAMMESA SADI | |
| 2014 | ~20.000 | 18.501 | ~1.5 | idem | |
| 2015 | ~20.000 | 17.331 | 2.607 | ABC + CAMMESA | máx SINP histórico |
| 2016 | 21.627 | 19.217 | ~2.41 | ABC (máx histórico) + CAMMESA | |
| 2017 | ~19.9-20.0 | 19.591 | ~0.4-0.8 | ABC + CAMMESA | 2017 mayor 6 años hasta 2023 |
| 2018 | ~19.9 | 18.993 | 477 | ABC + CAMMESA | mín SINP 2% |
| 2019 | 17.281 | 16.077 | 1.203 | EBY directa | web_fetch |
| 2020 | 14.857 neta | 13.192 | 1.664 | EBY directa | 15.039 bruta; sequía 9.271 m3/s |
| 2021 | 13.372 | ~11.058 | 2.314 | ABC | mín década, -33% vs promedio 2018 |
| 2022 | ~16-17 est. | — | 1.998 | ABC SINP + EBY oct récord | 2023-01 noticia: recuperación 2do sem; estimar 16.500-17.000 |
| 2023 | 19.916 | ~18.032 | 1.884 | ABC 2024-02-25 | mayor desde 2017 |
| 2024 | ~15.500 est. | — | — | Ratio 2024-12-13 "no alcanzará 2023" + BCP -21% | brecha 2024 sin cierre |
| 2025 | 16.103 (curado) / 20.000 (Tribuna bruta) | 13.022 | 3.081 | curados.py + La Tribuna 2026-01-29 | verificar bruta vs neta |

*2010 split estimado con 88,4/11,6.

**Pendientes para 2000-2009:** PDF cubre 1994-2012 mensual; con parseo se extrae 2000-2009 exacto (no hecho en esta pasada, ver §2). Valores de referencia: proyecto 19.800 GWh/año a cota 83 (alcanzada 2011-02-12); antes operó a cota 76 (1994-2006) con generación menor (ver serie hidrológica 1971-2019 caudal normal 14.397 m3/s).

## 5) Qué falta para cerrar 2000-2025

1. **Parsear PDF 1994-2012 para 2000-2009** (1 script, 2-3h) o pedir serie anual a EBY-Paraguay (correo `info@eby.gov.py` / Depto Técnico Ing. Leopoldo Melo).
2. **Confirmar 2022 total y 2024 total** — EBY no publicó annual; usar acumulado BCP/Itaipú report o pedir Informe Anual 2022/2024 a EBY. Ratio dice 2023 19.918 ≈ 19.916, 2024 <2023 ~15.5k.
3. **Resolver 2025 discrepancia** 16.103 vs 20.000 — verificar si curado es neto SADI+SINP o solo SADI; fuente Tribuna dice "generación bruta anual de 20.000 GWh".
4. **CAMMESAweb BASE_INFORME_MENSUAL_2026-07** (requiere credencial free) para SADI 2021-2025 mensual y validar split.

## 6) URLs clave guardadas

- `https://www.eby.gov.py/informe-de-produccion-anual-de-la-central-hidroelectrica-yacyreta/` (2020)
- `https://www.eby.gov.py/informe-sobre-generacion-de-energia-de-yacyreta/` (2019)
- `https://www.eby.gov.py/?s=informe+de+produccion+anual`
- `https://www.eby.gov.py/generacion-de-energia/` (PDFs)
- `https://www.eby.gov.py/wp-content/uploads/2019/12/YacyretaEnergiasMensualesDesdePuestaenMarcha.pdf`
- `https://www.abc.com.py/edicion-impresa/suplementos/economico/2024/02/25/yacyreta-paraguay-uso-7-y-argentina-93/` (serie 2013-2023 más completa)
- `https://datos.gob.ar/es/dataset/energia-datos-compania-administradora-mercado-mayorista-electrico-sa-cammesa/archivo/energia_6fb4550a...` (CAMMESA histórico)
- `https://campmesaweb.cammesa.com/informe-sintesis-mensual` (BASE 2026-07)
- `https://www.eby.gov.py/datos-oficiales-sobre-generacion-de-yacyreta-en-julio/` y `/datos-oficiales-sobre-generacion-de-la-central-hidroelectrica-yacyreta-marzo-2023/` (mensuales 2023 para reconstruir anual por suma si hace falta)

## 7) Recomendación conector

No inventar serie 2000-2025 con interpolación. Usar:
- **Primario:** EBY total (1994-2023 de ABC+EBY, 2025 de EBY) con `estado=verificado` donde hay URL directa, `estado=estimado` para 2022/2024.
- **Secundario:** CAMMESA SADI para cross-check mensual 2012+ (curaduría separada `yacyreta_sadi`).
- **PDF:** guardar como `fixtures/YacyretaEnergiasMensualesDesdePuestaenMarcha.pdf` + script `scripts/parse_yacyreta_pdf.py` con `// ponytail: parseo regex sobre extract_text, migrar a Tabula si falla en años con gráfico denso` para 2000-2012.

Skipped: OCR completo del PDF y scraping CAMMESAweb con login. Add when EBY confirme 2024 anual o se automatice parseo PDF.
