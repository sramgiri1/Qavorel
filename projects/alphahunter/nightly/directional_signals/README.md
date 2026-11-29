# AlphaHunter M15 Directional Signals

M15 converts AlphaHunter evidence into explicit directional signal records. It uses Brain v2 score, confidence, provider quality, triage buckets, alerts, outcome tracking, lightweight backtest context, news/catalysts, risk flags, earnings timing, trend fields, and data completeness.

Directional signals are disabled by default. They run only when explicitly enabled through the CLI or `ALPHAHUNTER_DIRECTIONAL_SIGNALS=true`.

## Signals

- `STRONG_BUY`: very strong setup with multiple confirmations and no major blockers.
- `BUY`: positive directional setup with enough evidence and acceptable risk/data quality.
- `WATCH`: interesting research candidate with incomplete confirmation.
- `HOLD`: maintain research coverage for a previously strong or confirmed candidate.
- `SELL_REVIEW`: deterioration requires manual review.
- `SELL`: multiple deterioration factors are present under AlphaHunter rules.
- `AVOID`: risk, catalyst, data, or provider issues override positive evidence.
- `NEEDS_REVIEW`: mixed or uncertain evidence.
- `DATA_BLOCKED`: critical data is missing or unreliable.

These are signal outputs only. AlphaHunter does not execute trades, place orders, connect to brokers, create order tickets, or manage allocation.

## Priority

Risk and data blockers override positive evidence:

```text
DATA_BLOCKED > AVOID > SELL > SELL_REVIEW > NEEDS_REVIEW > STRONG_BUY > BUY > HOLD > WATCH
```

Manual confirmation is required for every signal.

## Outputs

```text
projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json
projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md
projects/alphahunter/output/nightly/directional_signals/latest_directional_signal_summary.json
projects/alphahunter/output/nightly/directional_signals/directional_signal_input_diagnostics.json
projects/alphahunter/output/nightly/directional_signals/directional_signal_input_diagnostics.md
```

When enabled, the main nightly report gets a compact Directional Signals section and a path to the full signal report.

## Commands

FMP free tier is restrictive. Use `signals-only`, `preview-digest`, and `send-digest-test` for formatting and email verification because they read existing local outputs and should not spend provider calls.

Generate directional signals only from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Preview email with directional signals from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Send a test digest with directional signals from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

Only run the full scanner when fresh provider data is required:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --directional-signals
```

Disable directional signals:

```bash
python3 -m projects.alphahunter.nightly.run --disable-directional-signals
```

Open the signal diagnostics:

```bash
open projects/alphahunter/output/nightly/directional_signals/directional_signal_input_diagnostics.md
```

`--signals-only` also refreshes the local Data Freshness and Sector & Catalyst Watchlist outputs without live provider calls:

```text
projects/alphahunter/output/nightly/freshness/latest_freshness.md
projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.md
```

## Safety

Signal safety checks require visible enabled status, manual confirmation flags, no trade execution flags, no broker integration flags, and an audit trail. They block execution/order language and future-certainty language while allowing the explicit signal labels.

These directional signals are generated for research workflow support. They do not execute trades, place orders, connect to brokers, or guarantee performance. Manual review is required before any investment decision.
