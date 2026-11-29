# AlphaHunter Technical Indicators

M18 adds a shadow-mode technical confirmation layer using the PyPI package `ta==0.11.0`.

Install the optional dependency:

```bash
python3 -m pip install ta==0.11.0
```

Run technical indicators from existing local outputs:

```bash
python3 -m projects.alphahunter.nightly.run --technical-only
```

Outputs:

- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_indicators.json`
- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json`
- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_summary.json`
- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_report.md`
- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_directional_alignment.json`
- `projects/alphahunter/output/nightly/technical_indicators/latest_technical_directional_alignment.md`
- `projects/alphahunter/output/nightly/technical_indicators/history/{YYYY-MM-DD}_technical_summary.json`
- `projects/alphahunter/output/nightly/technical_indicators/history/{YYYY-MM-DD}_technical_signals.json`

M18A adds cleanup and calibration prep:

- duplicate technical risk flags are collapsed while evidence counts are preserved
- strong and positive confirmations include clean vs with-risk subtypes
- strong clean confirmation is reserved for strong trend, volume confirmation, and low volatility risk
- overextension explanations cite specific indicator evidence such as RSI, Stoch RSI, MFI, Bollinger, ATR, and Ulcer Index
- technical conflicts are reported without changing directional signals
- technical vs directional alignment is written for manual review
- daily technical snapshots are saved for future outcome tracking

M18 is local-output only. It does not call FMP, yfinance, Finnhub, or refresh provider caches. If local OHLCV history is missing, the ticker is marked as insufficient technical data.

Shadow mode means technical indicators are calculated and reported but do not alter Brain v2, Directional Signals, Alerts, Calibration, or Backtest logic.
