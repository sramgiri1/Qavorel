# AlphaHunter Alpha Score v1

Phase 5 converts raw Phase 4 signals into a deterministic 0-100 research-prioritization score. Alpha Score v1 is not investment advice, not a buy/sell/hold recommendation, not a return forecast, and not a trade instruction.

## Purpose

Alpha Score v1 helps research teams prioritize eligible AlphaHunter universe stocks for deeper review. It answers which stocks have stronger formula-based setups, which components contributed, which risk flags reduced the score, which inputs were missing, and how reproducible the calculation is.

## Signals vs. Scores

Phase 4 signals are raw facts or calculations, such as revenue growth or relative volume.

Phase 5 scores are formula-based summaries layered on top of those signals. Scores do not create evidence packages, recommendations, agent output, or investment conclusions.

## Required Inputs

The scoring engine reads:

- `projects/alphahunter/output/universe/latest_universe.json`
- `projects/alphahunter/output/signals/latest_signals.json`
- `projects/alphahunter/scoring/config/scoring_config.example.json`

The engine can also run against local fixtures for tests.

## Components

Alpha Score v1 uses:

- Growth Score: 0-20
- Acceleration Score: 0-20
- Profitability Score: 0-10
- Technical Momentum Score: 0-15
- Volume / Accumulation Score: 0-10
- Valuation Reasonableness Score: 0-10
- Industry Tailwind Score: 0-10
- Risk Penalty: -25 to 0

## Normalization

Positive component maximum is 95 raw points:

```text
20 + 20 + 10 + 15 + 10 + 10 + 10 = 95
```

The engine stores:

```text
positive_score_raw = sum(positive components)
positive_score_normalized = positive_score_raw / 95 * 100
total_score = clamp(positive_score_normalized + risk_penalty, 0, 100)
```

This normalization is preserved in score notes, formulas, summaries, and audit output.

## Risk Penalty

Risk penalty uses Phase 4 raw risk flags. Multiple penalties can stack, then the total is clamped to `-25` through `0`. The risk penalty is visible in component scores and explanations.

## Confidence

Confidence starts at `1.0` and is reduced for missing critical signals, missing secondary signals, structured signal errors, stale data, validation warnings, and signal coverage below the configured minimum.

Confidence bands:

- high: 0.85 to 1.00
- medium: 0.65 to 0.85
- low: 0.40 to 0.65
- very_low: below 0.40

## Data Quality

Score data quality is derived from signal data quality and component missing inputs. It records completeness, freshness, consistency, validation errors, warnings, missing fields, stale status, and validation timestamp using the Phase 1 `data_quality.schema.json` structure.

## Missing Data

Missing data does not disappear. Components score unavailable subcomponents as zero, reduce confidence, and write missing data notes. If the engine cannot build a score for a ticker, it writes a structured error record instead of crashing or silently skipping it.

## Industry Tailwind

Industry tailwind is deterministic in v1. It uses configured keyword rules over universe fields such as sector, industry, and company name. It does not use AI reasoning, live news, or sentiment.

## Reproducibility

Every score validates against Phase 1 `score.schema.json` and includes:

- component score breakdown
- raw signal values used
- formulas used
- calculation version
- missing data notes
- confidence
- data quality
- source reference

The audit file stores config, signal-file, and universe-file hashes.

## Outputs

The engine writes:

- `projects/alphahunter/output/scores/latest_scores.json`
- `projects/alphahunter/output/scores/top_50.json`
- `projects/alphahunter/output/scores/latest_score_summary.json`
- `projects/alphahunter/output/scores/latest_score_errors.json`
- `projects/alphahunter/output/scores/latest_scores.md`
- `projects/alphahunter/output/scores/audit_{timestamp}.json`

## Run Score Calculation

```bash
python3 projects/alphahunter/scoring/scripts/calculate_scores.py
```

Pass a config path as the first argument to use a custom config.

## Run Smoke Test

```bash
python3 projects/alphahunter/scoring/scripts/scoring_smoke_test.py
```

The smoke test is offline and requires no API keys.

## Run Tests

```bash
python3 -m unittest discover -s projects/alphahunter/scoring/tests
```

## Guardrails

Phase 5 does not fetch live data, require API keys, build evidence packages, build agents, build a dashboard, build earnings intelligence, build institutional discovery, create trade instructions, or generate investment advice.

## Next Phase

Phase 6 will use scores and raw signal references to build evidence packages. Evidence packages will add claim-level source traceability for research review.

