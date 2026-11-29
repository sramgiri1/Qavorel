# AlphaHunter Nightly Scanner MVP

This is the Monday-ready AlphaHunter scanner. It is a lightweight vertical slice that can be run manually every night with one command.

The scanner:

- Loads a configurable ticker universe from CSV.
- Fetches real price and company data with `yfinance` when run normally.
- Calculates practical momentum, volume, quality, growth, risk, and tailwind signals.
- Applies basic price, liquidity, market-cap, and history filters.
- Produces a ranked Top 25 research-candidate report.
- Saves JSON, Markdown, and run-log outputs.
- Continues when individual tickers fail.

It does not execute trades, place orders, connect to a broker, send email, or create buy/sell recommendations.

## Install yfinance

The default real-data path uses `yfinance` and requires no API key.

```bash
python3 -m pip install yfinance
```

If `yfinance` is missing, the scanner exits with a clear installation message. Tests use mocked data and do not require internet access.

## Edit the Universe

The starter universe is:

```text
projects/alphahunter/nightly/config/universe_seed.csv
```

It has two columns:

```text
ticker,name_optional
```

Edit this CSV to add or remove tickers. M1 intentionally does not depend on full exchange-master ingestion.

## Run the Scanner

From the repository root:

```bash
python3 -m projects.alphahunter.nightly.run
```

Direct script execution also works:

```bash
python3 projects/alphahunter/nightly/run.py
```

To use a custom config:

```bash
python3 -m projects.alphahunter.nightly.run path/to/nightly_config.json
```

## M3 Provider Hardening

M3 adds a lightweight provider fallback layer used directly by the nightly scanner. The default flow is:

1. Try Financial Modeling Prep if `ALPHAHUNTER_FMP_API_KEY` is set.
2. Try Finnhub if `ALPHAHUNTER_FINNHUB_API_KEY` is set.
3. Fall back to `yfinance`.

`yfinance` remains the no-key default fallback. Paid or free API providers are optional, and missing API keys do not stop the scan.

Provider config:

```text
projects/alphahunter/nightly/config/provider_config.example.json
```

Run with the default fallback mode:

```bash
python3 -m projects.alphahunter.nightly.run
```

Run with an explicit provider config:

```bash
python3 -m projects.alphahunter.nightly.run --provider-config projects/alphahunter/nightly/config/provider_config.example.json
```

Run in yfinance-only mode:

```bash
python3 -m projects.alphahunter.nightly.run --provider yfinance
```

Optional provider environment variables:

```bash
export ALPHAHUNTER_FMP_API_KEY="..."
export ALPHAHUNTER_FINNHUB_API_KEY="..."
export ALPHAHUNTER_POLYGON_API_KEY="..."
```

Polygon is a stub in M3. It exposes the same provider interface for future implementation but is disabled by default.

## Provider Cache

The provider layer uses a small JSON file cache when enabled:

```text
projects/alphahunter/output/nightly/provider_cache/
```

Cache TTLs are configured separately for quotes, price history, fundamentals, and company profiles. Cache files never include API keys. Corrupt cache files are ignored and refetched.

Use these flags when needed:

```bash
python3 -m projects.alphahunter.nightly.run --no-cache
python3 -m projects.alphahunter.nightly.run --refresh-cache
```

## Outputs

Outputs are saved to:

```text
projects/alphahunter/output/nightly/
```

Files:

- `latest_report.md`
- `latest_report.json`
- `top_25.json`
- `run_log.json`

## M18 Technical Indicators

M18 adds optional `ta==0.11.0` technical indicators in shadow mode. Shadow mode calculates technical confirmation evidence and writes reports, but does not change Brain v2, Directional Signals, Alerts, Calibration, or Backtest logic.

Install the optional package:

```bash
python3 -m pip install ta==0.11.0
```

Run technical indicators from existing local outputs:

```bash
python3 -m projects.alphahunter.nightly.run --technical-only
```

Disable technical indicators during a scanner run:

```bash
python3 -m projects.alphahunter.nightly.run --disable-technical-indicators
```

Technical indicators use only local OHLCV from scanner outputs and provider cache files. They do not call FMP, yfinance, Finnhub, or refresh provider caches. If local price history is missing, the ticker is marked as insufficient technical data.

Technical outputs are saved under:

```text
projects/alphahunter/output/nightly/technical_indicators/
```

Provider logs are saved to:

```text
projects/alphahunter/output/nightly/provider_logs/
```

Files:

- `latest_provider_summary.json`
- `provider_failures.json`
- `provider_field_sources.json`

## Score Meaning

The MVP score is a practical 0-100 scanner score:

- Growth Score: 0-25
- Momentum Score: 0-25
- Volume Score: 0-20
- Quality Score: 0-10
- Tailwind Score: 0-10
- Risk Penalty: 0 to -20

The score is a research-prioritization signal only. It is not a valuation opinion, forecast, or investment recommendation.

## Confidence Meaning

Confidence starts at 1.0 and is reduced for missing market cap, missing fundamentals, missing sector/industry, insufficient history, partial fetch failures, stale/missing volume metrics, provider fallback use, provider conflicts, and low data quality.

Low confidence does not automatically remove a candidate unless it fails a hard filter. It tells the reader that the report has incomplete input data.

## Data Quality

Every scanned ticker receives a provider data quality score and band. The data quality check considers required field coverage, price-history length, market-cap availability, sector/industry availability, provider conflicts, fallback usage, stale cache use, and provider failures.

The scanner records field-level provider sources so the report can show whether a value came from FMP, Finnhub, or yfinance. Provider data can differ across sources; conflicts are warned on instead of silently ignored.

## Risk Flags

Risk flags include:

- `price_below_200dma`
- `low_liquidity`
- `market_cap_too_small`
- `market_cap_too_large`
- `negative_1m_momentum`
- `far_below_52_week_high`
- `negative_free_cash_flow`
- `high_debt_to_equity`
- `missing_fundamentals`
- `insufficient_price_history`
- `data_fetch_error`

Risk flags are shown in the Markdown and JSON outputs.

## Missing Data

`yfinance` does not consistently provide every fundamental field for every ticker. Missing fundamentals and market cap are recorded instead of crashing the scan. Candidates with missing fundamentals can still appear if they pass hard price, liquidity, and price-history filters.

## Not Investment Advice

The report uses research-candidate language only. It does not recommend buying, selling, or holding any security.

Required report disclaimer:

```text
This scanner output is for research purposes only and is not investment advice. It does not recommend buying, selling, or holding any security. Scores are based on available data and may be incomplete or incorrect.
```

## Run Tests

```bash
python3 -m unittest discover projects/alphahunter/nightly/tests
```

Tests use mocked data and do not require live internet.

## Phase M2

Phase M2 added pre-market email and scheduling. M3 keeps the same scanner command, so M2 automation can continue using:

```bash
python3 -m projects.alphahunter.nightly.run
```

## Phase M4

Phase M4 adds AlphaHunter Brain v2, a lightweight ranking layer on top of the existing M1/M3 scanner score.

Brain v2 combines:

- Base scanner score
- Sector-relative rank
- Momentum confirmation
- Volume confirmation
- Tailwind match
- Optional earnings timing
- Optional provider catalyst flags
- Score change versus prior run
- Risk penalties and confidence/data quality

The base score remains available in JSON. Brain v2 adds `brain_v2_score`, `brain_v2_rank`, ranking flags, explanations, score-change fields, and history/watchlist state.

Run with Brain v2 enabled:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable Brain v2:

```bash
python3 -m projects.alphahunter.nightly.run --disable-brain-v2
```

Use a custom Brain v2 config:

```bash
python3 -m projects.alphahunter.nightly.run --brain-config projects/alphahunter/nightly/config/brain_config.example.json
```

Reset scanner state:

```bash
python3 -m projects.alphahunter.nightly.run --reset-state
```

History and state files are saved to:

```text
projects/alphahunter/output/nightly/history/
projects/alphahunter/output/nightly/state/
```

Brain v2 output files:

- `brain_v2_top_25.json`
- `brain_v2_summary.json`
- `history/{YYYY-MM-DD}_scanner_results.json`
- `state/latest_state.json`
- `state/previous_state.json`
- `state/watchlist_state.json`

Sector-relative ranking compares candidates within sector when enough peers exist. If sector peer count is too small or sector is missing, Brain v2 falls back to overall percentile or neutral points.

Score history compares the current run to prior state so the scanner can flag new entrants and score gainers. Watchlist state tracks first seen date, last seen date, times in Top 25, highest rank seen, latest score, latest Brain v2 score, latest risks, and current scanner-memory status.

Breakout flags identify candidates near 52-week highs with moving-average and volume confirmation. Volume surge flags identify elevated/high/extreme relative volume and dollar-volume expansion. Earnings flags use provider-supplied dates if available. Catalyst flags use deterministic keyword matching against provider-supplied news or analyst event data if available.

Brain v2 is still research-prioritization only. It does not execute trades, place orders, forecast future returns, or create investment recommendations.

## Phase M5

Phase M5 should run the scanner on a real universe, inspect actual outputs, tune weights, remove poor candidates, improve `universe_seed.csv`, and make the report useful for daily use before adding more infrastructure.

## M5 Calibration

M5 adds a read-only quality review and calibration layer. It runs after the scanner and Brain v2, inspects the generated outputs, and writes diagnostics that help improve daily report quality.

Calibration checks:

- Candidate quality and likely false positives
- Low confidence and low data quality names
- Missing fundamentals
- Liquidity warnings
- Extreme recent momentum
- Far-below-52-week-high candidates
- Provider conflicts
- Sector and industry concentration
- Universe seed duplicates, blanks, invalid tickers, and repeated scan problems
- Weight suggestions for Brain v2
- Report completeness and blocked language

Calibration suggestions are not applied automatically. The scanner does not edit `universe_seed.csv` and does not modify scoring weights.

Run scanner with calibration:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable calibration:

```bash
python3 -m projects.alphahunter.nightly.run --disable-calibration
```

Use a custom calibration config:

```bash
python3 -m projects.alphahunter.nightly.run --calibration-config projects/alphahunter/nightly/config/calibration_config.example.json
```

Calibration outputs are saved to:

```text
projects/alphahunter/output/nightly/calibration/
```

Files include:

- `latest_calibration_report.json`
- `latest_calibration_report.md`
- `candidate_diagnostics.json`
- `universe_cleanup_suggestions.json`
- `weight_suggestions.json`
- `sector_diagnostics.json`
- `risk_diagnostics.json`
- `report_diagnostics.json`

The calibration report is for research workflow improvement only. It does not execute trades, forecast future returns, or create investment recommendations.

## Phase M6

Phase M6 should add lightweight historical outcome tracking for scanner candidates after 1 day, 1 week, 1 month, and 3 months without building a full backtesting engine yet.

## M6 Outcome Tracking

M6 records each nightly Top 25 cohort and updates observed forward outcomes on later scanner runs. It is not backtesting: it does not model allocation, execution, slippage, transaction costs, or portfolio returns. It simply tracks how scanner candidates behaved after appearing.

Outcome tracking records selection rank, Brain v2 score, base score, confidence, quality status, tailwind category, risk flags, selection price, current price, current return, 1D/1W/1M/3M windows, max gain, max drawdown, and whether the candidate stayed in the Top 25.

Selection price uses the latest available scanner/provider close. If adjusted close is available from provider history, outcome windows use adjusted close; otherwise they fall back to close and record the available price data.

Outcome windows use trading-day counts:

- 1D: 1 trading day
- 1W: 5 trading days
- 1M: 21 trading days
- 3M: 63 trading days

Pending windows remain pending until enough trading days are available. Missing price data is recorded rather than hidden.

Run scanner with outcomes:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable outcomes:

```bash
python3 -m projects.alphahunter.nightly.run --disable-outcomes
```

Use a custom outcome config:

```bash
python3 -m projects.alphahunter.nightly.run --outcome-config projects/alphahunter/nightly/config/outcome_config.example.json
```

Reset the outcome store:

```bash
python3 -m projects.alphahunter.nightly.run --reset-outcome-store
```

Open the outcome report:

```bash
open projects/alphahunter/output/nightly/outcomes/latest_outcome_report.md
```

Outcome files are saved under:

```text
projects/alphahunter/output/nightly/outcomes/
```

M7 Watchlist Triage can use outcomes, calibration diagnostics, and scanner history to sort candidates into practical review buckets.

Outcome tracking is for research workflow improvement only. It does not create investment recommendations or claim future performance.

## Phase M7

Phase M7 adds watchlist triage. Triage turns the static Top 25 into practical review buckets that show what is new, what is improving, what has stayed strong, what needs review, what is high risk, what has weak tracked outcomes, and what has data quality issues.

Triage uses:

- Brain v2 Top 25 and score-change fields
- Calibration candidate diagnostics
- M6 outcome tracking
- Brain/watchlist state
- Provider and data quality context

The Top 25 remains the ranked scanner output. Triage is a workflow layer that organizes candidates by status and review priority.

Triage buckets:

- New Entrants
- Rising Candidates
- Confirmed Watchlist
- Breakout Watch
- Volume Surge Watch
- Upcoming Earnings Watch
- Needs Review
- High Risk
- Weak Outcome Candidates
- Dropped From Top 25
- Data Issue Candidates
- Cooling Off

The review queue highlights candidates to inspect first using deterministic priority scoring. Priority means research review order, not a trading instruction.

Triage memory is saved separately from Brain v2 state:

```text
projects/alphahunter/output/nightly/triage/watchlist_memory.json
```

Dropped candidates are saved to:

```text
projects/alphahunter/output/nightly/triage/dropped_candidates.json
```

Triage outputs are saved under:

```text
projects/alphahunter/output/nightly/triage/
projects/alphahunter/output/nightly/triage/buckets/
projects/alphahunter/output/nightly/triage/history/
```

Run scanner with triage:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable triage:

```bash
python3 -m projects.alphahunter.nightly.run --disable-triage
```

Use a custom triage config:

```bash
python3 -m projects.alphahunter.nightly.run --triage-config projects/alphahunter/nightly/config/triage_config.example.json
```

Reset triage memory:

```bash
python3 -m projects.alphahunter.nightly.run --reset-triage-memory
```

Open the triage report:

```bash
open projects/alphahunter/output/nightly/triage/latest_triage_report.md
```

When enabled, the main nightly report includes a compact `Watchlist Triage` section and points to the full triage report. M2 email can include the same compact summary from `latest_report.json`.

Triage is for research workflow organization only. It does not execute trades, place orders, forecast future returns, or create investment recommendations.

## Phase M8

Phase M8 should add Smart Alert Rules using scanner results, Brain v2 changes, calibration diagnostics, outcome tracking, and M7 triage buckets. Useful alert candidates include new entrants above a configured Brain v2 score, large score improvements, breakout flags, volume surge flags, confirmed watchlist entries, worsening high-risk flags, weak outcomes, and upcoming earnings windows.

## M8 Smart Alerts

M8 adds Smart Alerts, a compact layer that highlights the most important daily changes from scanner results, Brain v2, calibration, outcome tracking, and triage buckets.

Alerts are different from recommendations. They only identify research workflow changes that may deserve review.

Alert types:

- New high-score entrant
- Strong new entrant
- Score surge
- Rank surge
- Breakout watch with volume confirmation
- Volume surge
- Confirmed watchlist entry
- Upcoming earnings window
- Risk worsened
- Data quality issue
- Weak outcome detected
- Dropped sharply from Top 25
- Review queue priority

Severity levels:

- `critical`
- `important`
- `watch`
- `info`

Priority scoring combines alert type, Brain v2 score, rank, score change, rank change, confidence, data quality, risk flags, outcome weakness, upcoming earnings proximity, and bucket context. Priority means research review order only.

Deduplication uses ticker plus alert type and suppresses repeated alerts inside each configured cooldown window. A repeat can still appear if severity increases or priority rises materially.

Alert history is saved to:

```text
projects/alphahunter/output/nightly/alerts/alert_history.json
```

Alert outputs are saved under:

```text
projects/alphahunter/output/nightly/alerts/
projects/alphahunter/output/nightly/alerts/history/
```

Files include:

- `latest_alerts.json`
- `latest_alerts.md`
- `latest_alert_summary.json`
- `alert_history.json`
- `history/{YYYY-MM-DD}_alerts.json`

When enabled, the main nightly report includes a compact `Smart Alerts` section and M2 email can include the same alert summary from `latest_report.json`.

Run scanner with alerts:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable alerts:

```bash
python3 -m projects.alphahunter.nightly.run --disable-alerts
```

Use a custom alert config:

```bash
python3 -m projects.alphahunter.nightly.run --alert-config projects/alphahunter/nightly/config/alert_config.example.json
```

Reset alert history:

```bash
python3 -m projects.alphahunter.nightly.run --reset-alert-history
```

Open the alert report:

```bash
open projects/alphahunter/output/nightly/alerts/latest_alerts.md
```

Smart Alerts are for research workflow prioritization only. They do not execute trades, place orders, forecast future returns, or create investment recommendations.

## Phase M9

Phase M9 should improve the ticker universe so AlphaHunter scans more names while avoiding ETFs, funds, illiquid securities, broken tickers, duplicates, and persistent data-quality problems.

## M9 Universe Expansion and Cleanup

M9 adds a manual universe build system that expands and cleans the scanner universe before nightly scans use it.

Universe quality matters because noisy symbols create noisy reports. M9 keeps the scanner focused on eligible common-stock candidates and removes or flags symbols with structural, liquidity, provider, or data-quality problems.

M9 source files:

- `projects/alphahunter/nightly/config/universe_seed.csv`
- `projects/alphahunter/nightly/config/expanded_universe_seed.csv`
- `projects/alphahunter/nightly/config/manual_include.csv`
- `projects/alphahunter/nightly/config/manual_exclude.csv`
- `projects/alphahunter/nightly/config/persistent_exclusions.csv`
- `projects/alphahunter/nightly/config/universe_rules.json`
- `projects/alphahunter/nightly/config/sector_targets.example.json`

`universe_seed.csv` is the original compact starter file. `final_universe.csv` is the cleaned M9 output saved under:

```text
projects/alphahunter/output/nightly/universe/final_universe.csv
```

If `final_universe.csv` is missing, the scanner falls back to `universe_seed.csv`.

Hard exclusions include invalid symbols, manual excludes, persistent exclusions, ETFs/funds, warrants/units/preferreds, OTC/pink symbols when disabled, SPAC-like names, provider errors, insufficient price history, low liquidity, and market cap outside configured bounds.

Soft cleanup suggestions include low data quality, missing fundamentals, missing sector, missing market cap, provider conflicts, and other incomplete data cases.

M9 can use the M3 provider router for enrichment, but no paid provider is required. yfinance fallback remains available.

Automation does not rebuild the universe every morning by default. Universe enrichment can take time and may hit provider limits, so builds are manual for M9.

Build universe:

```bash
python3 -m projects.alphahunter.nightly.run --build-universe
```

Run scanner using M9 universe:

```bash
python3 -m projects.alphahunter.nightly.run --use-m9-universe
```

Disable M9 universe:

```bash
python3 -m projects.alphahunter.nightly.run --disable-m9-universe
```

Use a custom universe config:

```bash
python3 -m projects.alphahunter.nightly.run --build-universe --universe-config projects/alphahunter/nightly/config/universe_config.example.json
```

Open the universe report:

```bash
open projects/alphahunter/output/nightly/universe/universe_report.md
```

Universe management is scanner configuration and research workflow management only. It does not create investment recommendations or claim future performance.

## Phase M10

M10 makes Financial Modeling Prep the primary source for company profile and fundamental fields when `ALPHAHUNTER_FMP_API_KEY` is present. The scanner loads provider keys from the OS environment first, then local `.env` files at the repo root, current working directory, or `projects/alphahunter/.env`. Secrets are reported only as `present`, `missing`, or `invalid format`.

Provider priority:

- FMP: primary profile, market cap, fundamentals, earnings date, and recent news when available.
- Finnhub: optional secondary profile, quote, and financial metrics when `ALPHAHUNTER_FINNHUB_API_KEY` is present.
- yfinance: no-key fallback and preferred fallback for price history.

The provider router records field-level sources, formulas used by the FMP mapper, provider conflicts, missing fields, fallback use, cache hits/misses, and data-quality bands. Provider quality now affects candidate confidence: cleaner FMP fundamentals improve coverage, while missing fundamentals, conflicts, stale cache, or fallback-only data reduce confidence.

Local `.env` example:

```bash
ALPHAHUNTER_FMP_API_KEY=your_key_here
ALPHAHUNTER_FINNHUB_API_KEY=
ALPHAHUNTER_POLYGON_API_KEY=
```

Never commit a real `.env`; `.gitignore` excludes `.env` files and keeps `.env.example` trackable.

Default scanner:

```bash
python3 -m projects.alphahunter.nightly.run
```

FMP preferred:

```bash
python3 -m projects.alphahunter.nightly.run --provider fmp
```

yfinance-only fallback:

```bash
python3 -m projects.alphahunter.nightly.run --provider yfinance
```

Refresh provider cache:

```bash
python3 -m projects.alphahunter.nightly.run --refresh-cache
```

Provider validation only:

```bash
python3 -m projects.alphahunter.nightly.run --provider-validation-only
```

Live FMP smoke test:

```bash
python3 -m projects.alphahunter.nightly.run --live-provider-smoke --provider fmp
```

Open provider validation report:

```bash
open projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.md
```

Provider logs are written under:

```text
projects/alphahunter/output/nightly/provider_logs/
```

Key files:

- `latest_provider_summary.json`
- `latest_provider_validation.json`
- `latest_provider_validation.md`
- `provider_field_sources.json`
- `provider_conflicts.json`
- `provider_failures.json`

## Phase M11

M11 adds a lightweight historical backtest layer that tests AlphaHunter scanner rules against completed outcome windows. It is different from M6 outcome tracking: M6 records what happened to selected candidates, while M11 groups those records into simple rule tests such as Top 10 Brain v2, confidence-filtered Top 10, high-risk exclusion, low-data-quality exclusion, breakout candidates, new entrants, review queue candidates, score threshold, and price-above-200DMA variants.

This is not a full trading simulation. It uses equal-weight candidate basket returns only and does not model execution, slippage, taxes, leverage, shorts, position sizing, or portfolio accounting. Windows are 5, 21, and 63 trading days when completed local outcome data exists. SPY benchmark comparison is included when benchmark prices are available; otherwise the report records benchmark warnings and continues.

Backtest outputs are saved under:

```text
projects/alphahunter/output/nightly/backtests/
```

Key files:

- `latest_lightweight_backtest.json`
- `latest_lightweight_backtest.md`
- `latest_lightweight_backtest_summary.json`
- `strategy_results.json`
- `filter_comparison.json`

Default scanner with lightweight backtest:

```bash
python3 -m projects.alphahunter.nightly.run
```

Backtest only:

```bash
python3 -m projects.alphahunter.nightly.run --backtest-only
```

Disable lightweight backtest:

```bash
python3 -m projects.alphahunter.nightly.run --disable-lightweight-backtest
```

Custom config:

```bash
python3 -m projects.alphahunter.nightly.run --lightweight-backtest-config projects/alphahunter/nightly/config/lightweight_backtest_config.example.json
```

Open the backtest report:

```bash
open projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md
```

Backtest results are for scanner calibration and research workflow validation only. They do not predict future results and are not investment advice. M12 can use the compact backtest summary in the pre-market email digest.

## Phase M14

M14 adds News and Catalyst Intelligence Lite. It fetches recent provider news for the current Top 25, triage review queue, and important alert tickers, then applies deterministic keyword rules to identify catalyst categories such as product launches, partnerships, customer wins, contracts, earnings and guidance updates, analyst actions, financing risk, legal/regulatory issues, management changes, M&A, cybersecurity, healthcare milestones, defense awards, and AI/datacenter infrastructure news.

This is not sentiment trading or LLM research. The classifier only organizes recent news for manual review and may be incomplete or incorrect.

News outputs are saved under:

```text
projects/alphahunter/output/nightly/news/
```

Key files:

- `latest_news.json`
- `latest_catalysts.json`
- `latest_news_summary.json`
- `latest_news_report.md`
- `tickers/{TICKER}_news.json`

Default scanner with news:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable news:

```bash
python3 -m projects.alphahunter.nightly.run --disable-news
```

News only:

```bash
python3 -m projects.alphahunter.nightly.run --news-only
```

Refresh news cache:

```bash
python3 -m projects.alphahunter.nightly.run --refresh-news-cache
```

Open the news report:

```bash
open projects/alphahunter/output/nightly/news/latest_news_report.md
```

M14 feeds catalyst metadata into Brain v2 metadata, Smart Alerts, triage Catalyst Watch, and the HTML email digest. It is for research workflow prioritization only and is not investment advice.

## Phase M15

M15 adds a professional Directional Signal Engine. It combines Brain v2 score, confidence, provider quality, calibration diagnostics, Smart Alerts, triage buckets, outcome tracking, lightweight backtest context, news/catalysts, risk flags, earnings timing, trend/momentum fields, sector context, and data completeness into auditable signal records.

Directional signals are disabled by default. They run only through explicit opt-in:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --directional-signals
```

Signals implemented:

- `STRONG_BUY`
- `BUY`
- `WATCH`
- `HOLD`
- `SELL_REVIEW`
- `SELL`
- `AVOID`
- `NEEDS_REVIEW`
- `DATA_BLOCKED`

Priority is conservative:

```text
DATA_BLOCKED > AVOID > SELL > SELL_REVIEW > NEEDS_REVIEW > STRONG_BUY > BUY > HOLD > WATCH
```

Risk and data blockers override positive signals. Every signal includes supporting evidence, positive drivers, negative drivers, blocking issues, manual checks, source paths, manual confirmation required, no trade execution, and no broker integration.

Outputs are saved under:

```text
projects/alphahunter/output/nightly/directional_signals/
```

Key files:

- `latest_directional_signals.json`
- `latest_directional_signals.md`
- `latest_directional_signal_summary.json`

Generate signals only from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Disable directional signals:

```bash
python3 -m projects.alphahunter.nightly.run --disable-directional-signals
```

Open the signal report:

```bash
open projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md
```

Directional signals do not execute trades, place orders, connect to brokers, create order tickets, or manage allocation. Manual confirmation is required before any investment decision.

## Phase M16B

M16B adds production report hygiene, stricter directional-signal severity, local sector/catalyst watchlists, and data freshness visibility.

Key behavior:

- Fixture tickers such as `TEST` and `MOCK*` are blocked from production reports.
- `AVOID` is reserved for severe risk, severe data, severe catalyst, or severe stale-data blockers.
- Moderate issues such as partial data warnings, a single negative free cash flow flag, medium confidence, or missing outcome history usually become `NEEDS_REVIEW`.
- Sector & Catalyst Watchlists group current candidates by sector/tailwind context using local scanner, signal, alert, catalyst, and freshness outputs.
- Data Freshness checks local report timestamps and provider-validation age without live provider calls.

Outputs:

```text
projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.md
projects/alphahunter/output/nightly/freshness/latest_freshness.md
projects/alphahunter/output/nightly/production_hygiene_warnings.json
```

Low-FMP-usage verification:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

FMP free tier is restrictive. Use local-output flows for formatting and email verification; run the full scanner only when fresh provider data is needed.

## Phase M17

M17 adds Directional Signal Calibration v2. It replaces overly binary directional-signal rule outcomes with a local-output-only evidence scoring model.

For each existing signal record, M17 calculates:

- positive evidence score
- negative evidence score
- data reliability score
- trend confirmation score
- catalyst score
- outcome score
- backtest support score
- blocker severity score
- final signal confidence

The calibrated model keeps severe blockers conservative, but a single moderate issue such as medium confidence, partial data, or negative free cash flow no longer automatically dominates the final signal. Valid moderate candidates can resolve to `WATCH`; mixed or near-threshold candidates remain `NEEDS_REVIEW`; severe deterioration can resolve to `SELL_REVIEW` or `SELL`; critical missing data remains `DATA_BLOCKED`.

M17 is local-output only and makes no FMP/provider calls.

Generate calibrated signals from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Open the calibration report:

```bash
open projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_report.md
```

Preview email with calibrated signals:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Outputs are saved under:

```text
projects/alphahunter/output/nightly/signal_calibration/
```

Key files:

- `latest_calibrated_signals.json`
- `latest_calibrated_signals.md`
- `latest_signal_calibration_summary.json`
- `latest_signal_calibration_report.md`
- `threshold_suggestions.json`
- `threshold_suggestions.md`
