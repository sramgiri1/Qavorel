# AlphaHunter M6 Outcome Tracking

M6 records nightly scanner candidates and tracks their forward outcomes over simple windows. It is a feedback loop for improving the scanner, not a portfolio simulator.

## What It Tracks

- Current Top 25 selections
- Selection rank, Brain v2 score, base score, confidence, risk flags, and tailwind category
- Selection price and price date
- Current price and current return
- 1 trading day, 5 trading day, 21 trading day, and 63 trading day outcome windows
- Max gain and max drawdown since selection
- Whether a candidate stayed in or dropped from the Top 25

## Not Backtesting

Outcome tracking uses actual scanner appearances and later observed prices. It does not model allocation, execution, slippage, transaction costs, or portfolio returns.

## Files

Outputs are written under:

```text
projects/alphahunter/output/nightly/outcomes/
```

Key files:

- `candidate_outcomes.json`
- `selection_history.json`
- `latest_outcome_summary.json`
- `latest_outcome_report.json`
- `latest_outcome_report.md`
- `cohort_summary.json`
- `signal_attribution_summary.json`
- `risk_outcome_summary.json`
- `tailwind_outcome_summary.json`
- `cohorts/{YYYY-MM-DD}_cohort.json`

## Commands

Default scanner with outcomes:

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

Reset backs up existing outcome store files before starting a new store.

Open the report:

```bash
open projects/alphahunter/output/nightly/outcomes/latest_outcome_report.md
```

## Disclaimer

This outcome report tracks historical scanner candidates for research workflow improvement only. It is not investment advice and does not recommend buying, selling, or holding any security. Historical outcomes do not guarantee future performance.
