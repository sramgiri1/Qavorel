# AlphaHunter Core Signal Engine

Phase 4 calculates raw, reproducible research signals for stocks in the eligible AlphaHunter universe. A signal is a factual calculation from normalized inputs. It is not a score, ranking, recommendation, or investment conclusion.

## Purpose

The signal engine converts Phase 1 canonical data and Phase 3 universe membership into Phase 1 `signal.schema.json` records. Every signal includes its formula, input fields, source inputs, calculation version, confidence, data quality, and error state.

## Signals vs. Scores

Signals are facts or calculations, such as `revenue_growth_yoy = 0.3226` or `price_above_50dma = false`.

Scores are opinions layered on top of signals. Phase 4 does not create Alpha Scores, rankings, buy/sell labels, or high-conviction labels.

## Signal Categories

Implemented Phase 4 categories:

- `growth`: revenue, EPS, cash flow, gross profit, and net income growth.
- `acceleration`: changes in YoY growth, margin acceleration, and trend slope.
- `technical`: moving averages, price above moving averages, 52-week distances, and trailing returns.
- `volume`: average volume, average dollar volume, relative volume, and volume trend slope.
- `valuation`: market cap, price-to-sales, price-to-free-cash-flow, earnings yield, growth-adjusted P/S, and EV/Sales.
- `quality`: margins, debt ratios, return on equity, revenue per share, and share count growth.
- `risk`: raw boolean flags for visible risk conditions.

Earnings intelligence and institutional discovery are intentionally excluded from Phase 4.

## Calculation Lifecycle

1. Load `config/signal_config.example.json`.
2. Load the Phase 3 universe file.
3. Use the Phase 2 provider registry.
4. Fetch normalized mock provider records for each ticker.
5. Build a `SignalInputBundle`.
6. Run registered signal calculators.
7. Validate each output against Phase 1 `signal.schema.json`.
8. Write JSON, Markdown, error, summary, and audit outputs.

## Required Inputs

The engine uses normalized:

- company profile records
- security records
- daily price records
- quarterly fundamentals
- annual fundamentals
- Phase 3 universe records

All provider outputs must stop at the provider abstraction layer and normalize into Phase 1 schemas before signals consume them.

## Formulas

Formulas are stored in `config/signal_definitions.json` and copied into every signal output. The runtime `calculation_version` from `signal_config.example.json` is also embedded in each signal.

## Source Inputs

Each signal records `source_inputs` with entity type, entity ID, field name, and source reference. This makes a signal reproducible from stored normalized records without relying on provider-specific payloads.

## Missing Data

If a signal cannot be calculated, the engine emits a structured signal record with:

- `value.reported_value = null`
- `confidence = 0.1`
- `data_quality.quality_status = partial`
- `data_quality.missing_fields`
- `error_state.has_error = true`

Failed signals are not silently skipped.

## Confidence and Data Quality

Successful calculated signals default to high confidence for mock fixture data, while missing-input signals use low confidence and partial data quality. Data quality captures validation errors, warnings, missing fields, stale status, and validation timestamp.

## Schema Validation

Every signal is validated against:

`projects/alphahunter/data/schemas/signal.schema.json`

Validation failures are written to `latest_signal_errors.json` and the audit file.

## Phase 3 Universe Usage

The default config reads:

`projects/alphahunter/output/universe/latest_universe.json`

Only included universe records are processed. Universe membership is only scan eligibility, not a recommendation.

## Outputs

The engine writes:

- `projects/alphahunter/output/signals/latest_signals.json`
- `projects/alphahunter/output/signals/latest_signals.md`
- `projects/alphahunter/output/signals/latest_signal_summary.json`
- `projects/alphahunter/output/signals/latest_signal_errors.json`
- `projects/alphahunter/output/signals/audit_{timestamp}.json`

The audit file explains ticker-level status, missing data, validation failures, signal counts by category, and config/universe hashes.

## Run Signal Calculation

```bash
python3 projects/alphahunter/signals/scripts/calculate_signals.py
```

Pass a config path as the first argument to use a custom config.

## Run Smoke Test

```bash
python3 projects/alphahunter/signals/scripts/signal_smoke_test.py
```

The smoke test uses the mock provider and does not require API keys or network access.

## Run Tests

```bash
python3 -m unittest discover -s projects/alphahunter/signals/tests
```

## Guardrails

Phase 4 does not fetch live data, require API keys, build scores, rank stocks, build agents, build a dashboard, create buy/sell recommendations, or generate investment advice.

## Next Phase

Phase 5 will use these raw signals to build Alpha Score v1. That scoring layer must preserve the same formula, evidence, audit, and reproducibility standards.

