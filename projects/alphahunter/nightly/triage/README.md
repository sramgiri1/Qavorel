# AlphaHunter M7 Watchlist Triage

M7 organizes the nightly scanner output into practical review buckets. It uses Brain v2 scores, calibration diagnostics, outcome tracking, and watchlist memory to answer what is new, what is improving, what remains strong, what needs review, and what has data or risk issues.

Triage is workflow organization only. It does not execute trades, place orders, calculate portfolio returns, or create investment recommendations.

## Inputs

Default inputs are configured in:

```text
projects/alphahunter/nightly/config/triage_config.example.json
```

The triage engine reads:

- `latest_report.json`
- `top_25.json`
- `brain_v2_top_25.json`
- `brain_v2_summary.json`
- `candidate_diagnostics.json`
- `watchlist_state.json`
- `latest_outcome_summary.json`
- `candidate_outcomes.json`
- `risk_diagnostics.json`
- `sector_diagnostics.json`
- provider summary data when available

Optional inputs can be missing. The engine records warnings and continues with available context.

## Buckets

M7 writes these deterministic buckets:

- New Entrants: candidates newly appearing in the Brain v2 Top 25.
- Rising Candidates: candidates with meaningful score, rank, or confidence improvement.
- Confirmed Watchlist: candidates that repeatedly appear and remain above score/confidence thresholds.
- Breakout Watch: candidates near 52-week highs with moving-average and volume confirmation.
- Volume Surge Watch: candidates with elevated, high, or extreme relative volume.
- Upcoming Earnings Watch: candidates with provider-supplied earnings dates inside the configured window.
- Needs Review: candidates with promising scores but missing data, risk flags, or low confidence.
- High Risk: candidates with serious risk flags or low data quality despite strong ranking.
- Weak Outcome Candidates: candidates with tracked outcomes below configured thresholds.
- Dropped From Top 25: candidates that previously appeared and dropped out.
- Data Issue Candidates: candidates with missing fundamentals, provider conflicts, stale data, missing price, or low data quality.
- Cooling Off: candidates with weakening score, rank, momentum, or confidence.

## Review Queue

The review queue combines bucket membership and priority scoring into a short list of candidates to inspect first. Review actions are limited to research workflow actions such as:

- `review_report`
- `check_recent_news`
- `check_earnings_date`
- `inspect_risk_flags`
- `verify_data_quality`
- `monitor_only`
- `remove_from_manual_watchlist_candidate`

Priority means review order. It is not a trading instruction.

## Watchlist Memory

Triage memory is stored separately from Brain v2 state:

```text
projects/alphahunter/output/nightly/triage/watchlist_memory.json
```

It tracks first seen date, last seen date, times in Top 25, bucket appearances, highest Brain v2 score, latest Brain v2 score, highest rank, latest rank, latest buckets, and latest status.

## Dropped Candidate Tracking

Dropped candidates are written to:

```text
projects/alphahunter/output/nightly/triage/dropped_candidates.json
```

The dropped tracker compares current Brain v2 Top 25 candidates to triage memory and marks candidates that are no longer present.

## Outputs

Triage outputs are saved under:

```text
projects/alphahunter/output/nightly/triage/
```

Main files:

- `latest_triage_report.json`
- `latest_triage_report.md`
- `latest_triage_summary.json`
- `review_queue.json`
- `watchlist_memory.json`
- `dropped_candidates.json`
- `history/{YYYY-MM-DD}_triage_snapshot.json`

Bucket files are saved under:

```text
projects/alphahunter/output/nightly/triage/buckets/
```

## Run

Default scanner with triage:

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

Open the report:

```bash
open projects/alphahunter/output/nightly/triage/latest_triage_report.md
```

## Report Integration

When triage is enabled, the main nightly Markdown report gets a compact `Watchlist Triage` section with review queue count, bucket counts, top review-first candidates, and the path to the detailed triage report.

M2 email can include the same compact triage summary when it reads the latest report JSON.

## Not Investment Advice

The triage report uses research workflow language only.

Required triage disclaimer:

```text
This triage report is for research workflow organization only. It is not investment advice and does not recommend buying, selling, or holding any security.
```

M8 Smart Alert Rules can use triage buckets to create configurable alerts for new entrants, score changes, breakout flags, confirmed watchlist entries, high-risk changes, weak outcomes, and upcoming earnings windows.
