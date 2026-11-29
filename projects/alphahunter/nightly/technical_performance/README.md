# AlphaHunter Technical Performance

M19 tracks whether M18/M18A technical confirmation is useful over future outcome windows.

Run from existing local outputs:

```bash
python3 -m projects.alphahunter.nightly.run --technical-performance-only
```

Outputs:

- `projects/alphahunter/output/nightly/technical_performance/technical_signal_events.json`
- `projects/alphahunter/output/nightly/technical_performance/technical_outcome_windows.json`
- `projects/alphahunter/output/nightly/technical_performance/latest_technical_performance.json`
- `projects/alphahunter/output/nightly/technical_performance/latest_technical_performance.md`
- `projects/alphahunter/output/nightly/technical_performance/latest_technical_performance_summary.json`
- `projects/alphahunter/output/nightly/technical_performance/technical_alignment_performance.json`
- `projects/alphahunter/output/nightly/technical_performance/technical_indicator_effectiveness.json`
- `projects/alphahunter/output/nightly/technical_performance/technical_calibration_suggestions.json`
- `projects/alphahunter/output/nightly/technical_performance/technical_calibration_suggestions.md`

M19 is local-output only. It does not call FMP, yfinance, Finnhub, or refresh provider caches. If a forward window has not elapsed, it is marked pending. If local price data is missing, it is marked unavailable.

Technical performance tracking does not change Brain v2, Directional Signals, Alerts, Calibration, or Backtest logic. Calibration suggestions are advisory and `apply_automatically` is always false.
