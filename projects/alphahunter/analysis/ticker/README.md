# Qavorel Ticker Analysis

Single ticker analysis is a research-only workflow. It resolves one ticker or supported company name, loads quote/OHLCV data, computes technical indicators, builds a setup plan when the data supports it, attaches market/sector sentiment and news context, generates a chart pack, and writes local HTML/JSON/Markdown reports.

It never creates sandbox, production-preview, production-place, or live-order broker tickets. Execution validation remains in the sandbox, production preview, and future live profiles.

Primary commands:

```bash
python3 -m projects.alphahunter.automation.run_premarket --smart-profile ticker-analysis --ticker AAPL
python3 -m projects.alphahunter.automation.run_premarket --analyze-ticker AAPL
python3 -m projects.alphahunter.automation.run_premarket --smart-profile ticker-analysis --ticker AAPL --send-ticker-analysis-email
```

Outputs are written under:

```text
projects/alphahunter/output/analysis/ticker/{TICKER}/
```
