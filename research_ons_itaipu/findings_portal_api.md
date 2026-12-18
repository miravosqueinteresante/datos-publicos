# ONS Portal & CKAN API Structure

## Portal
- URL: https://dados.ons.org.br
- CKAN-based open data portal
- 82 datasets available
- Hosted on AWS (S3 for files)

## API
- CKAN API: `https://dados.ons.org.br/api/3/action/`
- Standard CKAN endpoints: `package_show`, `package_list`, etc.
- No authentication required
- MCP endpoint available for AI assistants: `https://mcp.dados.tiago.ons.org.br/`

## Dataset: geracao_itaipu
- Created: 2026-02-06
- Last modified: 2026-08-30
- 5 resources (PDF, JSON, Parquet, CSV, XLSX)
- Tags: Geração, Histórico da Operação, Horário
- License: CC-BY
