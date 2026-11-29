# AlphaHunter Sector & Catalyst Watchlists

M16B groups current local scanner candidates by sector/tailwind context and links local catalyst, alert, directional signal, and freshness metadata.

The module is local-output only. It reads existing AlphaHunter JSON reports and does not call FMP, yfinance, Finnhub, or any live provider.

Outputs:

- `projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.json`
- `projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.md`
- `projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlist_summary.json`

Run through the low-provider-usage flow:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Then preview the email:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

