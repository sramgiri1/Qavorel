# AlphaHunter M8 Smart Alerts

M8 creates compact research workflow alerts from scanner changes, Brain v2 scores, calibration diagnostics, outcome tracking, and M7 triage buckets. Alerts highlight what changed and what deserves review first.

Smart Alerts are not recommendations. They do not execute trades, place orders, model a portfolio, or claim future performance.

## Inputs

Default config:

```text
projects/alphahunter/nightly/config/alert_config.example.json
```

The alert engine reads:

- Brain v2 Top 25
- Triage report, summary, and review queue
- Calibration candidate diagnostics
- Outcome tracking records
- Triage watchlist memory
- Dropped candidates
- Provider summary when available

Optional inputs can be missing. Rules that need missing inputs simply produce no alerts and add warnings.

## Alert Types

Implemented alert rules:

- `high_score_new_entrant`
- `strong_new_entrant`
- `score_surge`
- `rank_surge`
- `breakout_confirmed`
- `volume_surge`
- `confirmed_watchlist_entry`
- `upcoming_earnings_soon`
- `risk_worsened`
- `data_quality_issue`
- `weak_outcome_detected`
- `dropped_sharply`
- `review_queue_priority`

## Severity and Priority

Every alert receives a 0-100 review priority and one severity:

- `critical`
- `important`
- `watch`
- `info`

Priority means review order. It is not a trading instruction.

## Deduplication and History

Alert history is saved to:

```text
projects/alphahunter/output/nightly/alerts/alert_history.json
```

Deduplication compares ticker plus alert type. Alerts inside the configured cooldown window are suppressed unless severity increases or priority rises materially. Suppressed alerts are retained in the report summary.

## Outputs

```text
projects/alphahunter/output/nightly/alerts/latest_alerts.json
projects/alphahunter/output/nightly/alerts/latest_alerts.md
projects/alphahunter/output/nightly/alerts/latest_alert_summary.json
projects/alphahunter/output/nightly/alerts/alert_history.json
projects/alphahunter/output/nightly/alerts/history/{YYYY-MM-DD}_alerts.json
```

The main nightly report gets a compact `Smart Alerts` section. M2 email can include the same compact alert summary from `latest_report.json`.

## Commands

Default scanner with alerts:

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

Open the report:

```bash
open projects/alphahunter/output/nightly/alerts/latest_alerts.md
```

## Disclaimer

Required alert disclaimer:

```text
This alert report is for research workflow prioritization only. It is not investment advice and does not recommend buying, selling, or holding any security.
```

M9 should improve the scanned universe by expanding coverage while filtering out ETFs, funds, illiquid securities, broken tickers, duplicates, and persistent data-quality problems.
