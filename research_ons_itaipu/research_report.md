# Research Report: ONS (Brazil) as Data Source for Itaipú Generation

## Executive Summary

**Recommendation: USE THIS SOURCE — excellent fit for our connector.**

Brazil's ONS (Operador Nacional do Sistema Elétrico) has a fully open, well-structured CKAN data portal with hourly Itaipú generation data dating back to 2000. No API key required. CSV/Parquet/JSON/XLSX available for direct download from S3.

---

## API Details

### Portal
- **URL**: https://dados.ons.org.br
- **CKAN API Base**: `https://dados.ons.org.br/api/3/action/`
- **Dataset name**: `geracao_itaipu`

### Direct File Downloads (S3)
| Format | URL | Size |
|--------|-----|------|
| CSV | `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/GERACAO_ITAIPU.csv` | 14.8 MB |
| Parquet | `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/GERACAO_ITAIPU.parquet` | 8.4 MB |
| XLSX | `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/GERACAO_ITAIPU.xlsx` | 10.8 MB |
| Data Dictionary (JSON) | `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/DicionarioDados_Geracao_Itaipu_Binacional.json` | — |
| Data Dictionary (PDF) | `https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/DicionarioDados_Geracao_Itaipu_Binacional.pdf` | — |

### CKAN API Endpoints
- **Dataset metadata**: `GET /api/3/action/package_show?id=geracao_itaipu`
- **Package list**: `GET /api/3/action/package_list` (82 datasets total)
- **Resource URLs**: Direct S3 links (no CKAN datastore — files are static on S3)

---

## Data Available

### Dataset: "Geração de Itaipu Binacional - Base horária"

**Description**: Hourly generation data from UHE Itaipu Binacional, obtained from ONS Supervision and Control System.

### Columns (CSV semicolon-delimited)
| Column | Type | Description |
|--------|------|-------------|
| `din_instante` | DATETIME (YYYY-MM-DD HH:MM:SS) | Measurement timestamp |
| `val_itaipu_total` | FLOAT (MWmed) | Total generation from all units |
| `val_itaipu_60hz` | FLOAT (MWmed) | Generation from 60 Hz sector (Brazil side) |
| `val_itaipu_50hz` | FLOAT (MWmed) | Generation from 50 Hz sector (Paraguay side) |
| `val_itaipu_50hz_br` | FLOAT (MWmed) | 50 Hz power destined to Brazil (measured at CC converters, Foz do Iguaçu 50 Hz) |
| `val_itaipu_br` | FLOAT (MWmed) | Total power to Brazil = `val_itaipu_60hz` + `val_itaipu_50hz_br` |

### Coverage
- **Start date**: 2000-01-01
- **End date**: 2026-08-28 (updated daily)
- **Granularity**: Hourly
- **Update schedule**: Daily at 12:00 and 19:00 (UTC-3)
- **Historical depth**: 26+ years

### Data Format
- **CSV**: UTF-8, semicolon (`;`) delimited, decimal point (`.`) separator
- **Parquet**: Columnar format, efficient for analysis
- **XLSX**: Excel format, comma (`,`) decimal separator

---

## Authentication & Rate Limits

- **Auth required**: NO (completely open)
- **Rate limits**: None documented (CKAN API, hosted on AWS)
- **License**: Creative Commons Attribution (CC-BY)
- **Contact**: relacionamento.agentes@ons.org.br

---

## MCP Integration (Bonus)

ONS also offers an MCP (Model Context Protocol) endpoint for AI assistants:
- **Endpoint**: `https://mcp.dados.tiago.ons.org.br/`
- **No auth required**
- Tools: `buscar_dataset`, `descrever_dataset`, `executar_sql` (DuckDB on Parquet), `analisar`
- This is for AI assistants, not for our connector, but shows maturity of the data ecosystem.

---

## Feasibility Assessment

### Strengths
1. **Perfect data**: Hourly Itaipú generation with 50Hz/60Hz split and Brazil/Paraguay allocation — exactly what we need
2. **26+ years of history**: From 2000 to present
3. **No auth needed**: Direct S3 downloads, no API keys
4. **Multiple formats**: CSV (simple), Parquet (efficient)
5. **Reliable source**: ONS is the official Brazilian grid operator
6. **Daily updates**: Fresh data twice daily
7. **CKAN API**: Standard, well-documented interface
8. **CC-BY license**: Can reuse with attribution

### Limitations
1. **Portuguese only**: All metadata in Portuguese (column names are programmatic, not an issue)
2. **No real-time data**: Historical only (updated at 12h and 19h)
3. **S3 static files**: No streaming API — must download full 14.8 MB CSV each time
4. **Not Paraguay perspective**: This is from Brazil's grid operator; Paraguay's perspective would come from ANDE

### Comparison with ANDE Connector

| Aspect | ANDE | ONS |
|--------|------|-----|
| Data format | PDF extraction | CSV/Parquet download |
| Complexity | High (PDF parsing) | Low (direct download) |
| Reliability | Medium (PDF structure changes) | High (structured data) |
| Data quality | Manual extraction | Official supervision system |
| Update frequency | Irregular | Daily |

---

## Connector Strategy Recommendation

**Use ONS as the PRIMARY source for Itaipú generation data.**

The connector should:
1. Download CSV from S3 (or use Parquet for efficiency)
2. Parse semicolon-delimited CSV
3. Map columns to our schema
4. Store with ONS attribution and URL as provenance
5. Update daily (or on-demand)

Optional enhancements:
- Use CKAN API to check for updates before downloading
- Cache locally to avoid repeated 14.8 MB downloads
- Cross-reference with ANDE data when available

---

## Related Datasets (ONS Portal)

Other Itaipú-relevant datasets on ONS:
- `geracao-usina-2`: Generation by plant (hourly) — includes Itaipú among others
- `intercambio-internacional`: International exchange (hourly) — Brazil-Paraguay flows
- `geracao-exportacao-internacional`: Commercial export generation

---

## Sources
- Portal: https://dados.ons.org.br
- Dataset: https://dados.ons.org.br/dataset/geracao_itaipu
- CKAN API: https://dados.ons.org.br/api/3/action/package_show?id=geracao_itaipu
- Data Dictionary: https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/geracao_itaipu/DicionarioDados_Geracao_Itaipu_Binacional.json
- AWS Registry: https://registry.opendata.aws/ons-opendata-portal/
- GitHub: https://github.com/ONSBR/DadosAbertos
