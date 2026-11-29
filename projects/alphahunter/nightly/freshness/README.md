# Qavorel Data Freshness

Migration note: internal paths may still use `projects/alphahunter`, and `ALPHAHUNTER_*` env vars remain legacy-compatible while `QAVOREL_*` is preferred.

M16B adds local stale-data visibility for reports, provider validation, news, alerts, triage, backtests, and directional signal outputs.

This module only checks local files and timestamps. It does not call FMP, yfinance, Finnhub, or any live provider.

Outputs:

- `projects/alphahunter/output/nightly/freshness/latest_freshness.json`
- `projects/alphahunter/output/nightly/freshness/latest_freshness.md`
- `projects/alphahunter/output/nightly/freshness/latest_freshness_summary.json`

Use local-output verification first:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Open the report:

```bash
open projects/alphahunter/output/nightly/freshness/latest_freshness.md
```
