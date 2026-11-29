# AlphaHunter Backtesting Engine

Phase 10 validates whether Alpha Score v1 and its underlying signals showed historical usefulness in local, reproducible tests.

Backtesting comes before research agents because agents should summarize tested evidence, not create persuasive narratives around untested signals.

## Purpose

The engine answers:

- Whether higher Alpha Score groups performed differently from lower-scoring groups in mock historical data.
- Which score components were useful in the fixture period.
- Which strategy rules had higher drawdown, turnover, or cash drag.
- Whether results were affected by point-in-time, survivorship, stale-data, benchmark, price-history, or execution assumptions.
- Whether the run can be reproduced from config, input hashes, strategy definitions, and audit artifacts.

Backtest results are hypothetical, based on historical data and assumptions, and do not guarantee future performance. This system is for research validation only.

## Modes

Phase 10 supports:

- `fixture`: uses local mock JSON fixtures for tests and smoke tests.
- `file`: reserved for local historical JSON or CSV datasets using the same contracts.
- `provider`: reserved for future provider-backed historical datasets.

No live data is fetched, no API keys are required, and no provider integration is used in Phase 10.

## Inputs

The default config reads:

- `fixtures/mock_historical_universe_snapshots.json`
- `fixtures/mock_historical_signal_snapshots.json`
- `fixtures/mock_historical_score_snapshots.json`
- `fixtures/mock_historical_price_history.json`
- `fixtures/mock_benchmark_price_history.json`

Snapshots must include `available_at` timestamps so strategy selection can be point-in-time filtered.

## Point-In-Time Requirements

`point_in_time.py` enforces:

- universe snapshots must be available by the rebalance date
- signal snapshots must have `available_at <= rebalance_date`
- score snapshots must have `available_at <= rebalance_date`
- generated timestamps after the rebalance date are excluded from selection
- future prices are only used for return calculation, not selection

## Bias Controls

`bias_checks.py` covers:

- lookahead bias
- survivorship-bias warnings
- missing delisted or disappearing ticker handling
- stale score data
- missing benchmark data
- incomplete selected-security price history
- unrealistic execution assumptions
- concentration risk

Warnings are written to summaries and audit files. Failed checks are not silently ignored.

## Strategies

The registry supports:

- `top_alpha_score`
- `top_growth_score`
- `top_acceleration_score`
- `top_momentum_score`
- `low_risk_alpha`
- `score_threshold`
- `component_leader`

Definitions live in `config/strategy_definitions.json`. Strategies receive only point-in-time filtered inputs.

## Rebalance Logic

`rebalance_rules.py` supports:

- daily
- weekly
- monthly
- quarterly
- annually

The default is monthly on the last available trading day in the fixture price calendar.

## Portfolio Simulation

`portfolio_simulator.py` starts with configured capital, runs strategy selection at each rebalance date, applies target weights, creates simulated trades, applies transaction costs and slippage, tracks cash, marks holdings to market, and records equity curves.

No shorting, leverage, options, broker integration, order routing, or execution capability is implemented.

## Costs And Slippage

`transaction_costs.py` supports:

- fixed commission per trade
- commission in basis points
- slippage in basis points
- market impact in basis points

Default slippage is 10 bps. Zero-cost simulations are allowed only as assumptions and trigger a bias warning.

## Metrics

`performance_metrics.py` calculates:

- total return
- CAGR
- periodic returns
- volatility
- downside volatility
- Sharpe ratio
- Sortino ratio
- max drawdown
- win rate
- average winner and loser
- profit factor
- turnover
- average holding period
- exposure percentage
- cash percentage
- trade count

`benchmark_comparison.py` compares each strategy to the fixture `MOCK_SPY` benchmark.

## Outputs

Backtest outputs are written to `projects/alphahunter/output/backtests/`:

- `latest_backtest_result.json`
- `latest_backtest_summary.json`
- `latest_backtest_report.md`
- `latest_backtest_errors.json`
- `latest_equity_curves.json`
- `latest_trades.json`
- `latest_holdings_by_rebalance.json`
- `audit_{timestamp}.json`

The audit includes input hashes, assumptions, rebalance dates, strategies run, point-in-time validation, bias checks, metric summary, warnings, and errors.

## Run Backtest

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/backtesting/scripts/run_backtest.py
```

Pass a config path as the first argument to override the default fixture config.

## Run Smoke Test

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/backtesting/scripts/backtest_smoke_test.py
```

The smoke test patches socket creation so network calls fail immediately.

## Run Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover projects/alphahunter/backtesting/tests
```

## Future Agent Use

Phase 7 research agents can later use backtest summaries, evidence packages, and audits as cited context. Agents must remain bounded by the same guardrails and should not invent narratives beyond validated evidence.
