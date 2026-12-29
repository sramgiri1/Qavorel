# Qavorel TradeGuard

The trading package is the gated E*TRADE execution layer. It is separate from read-only research policy and does not place live orders by default.

Sandbox, production preview, and live paths share one canonical candidate → execution-fill → quote refresh → news/sentiment → risk/account-check pipeline. They differ only by environment, sizing parameters, and confirmation rules.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

Default status:

- Live placement disabled.
- Kill switch enabled.
- Manual confirmation required.
- Market orders, options, short selling, and same-day exits blocked.
- Trade eligibility limited to complete S&P 500 Top Setups.

## Local Finnhub paper trading

Use this mode to prove the strategy before providing production E*TRADE keys.
It reuses sandbox-5 candidate selection, news, sentiment, readiness, and risk
checks, then records simulated fills in a separate local ledger priced from
Finnhub `/quote`. This mode never calls E*TRADE and does not require email.

```bash
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-5
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-refresh
python3 -m projects.alphahunter.automation.run_premarket --finnhub-paper-close AAPL
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-performance
```

Quote freshness window: 60 seconds. Finnhub `/quote` has no bid/ask, so fills
use last price plus a default 10 bps slippage (`--finnhub-paper-slippage-bps`).
Fills and exits run only during the NYSE regular session.

Outputs:

- `projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_orders.json`
- `projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.json`
- `projects/alphahunter/output/trading/finnhub_paper/latest_finnhub_paper_performance.html`
- `projects/alphahunter/output/trading/finnhub_paper/finnhub_paper_ledger.json`
