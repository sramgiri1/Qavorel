# Qavorel Local Runbook

Use this Mac-local workflow for daily Qavorel operation.

## Daily Flow

1. Let cron or launchd run the pre-market automation.
2. Confirm the email digest arrived.
3. Review Smart Alerts, Review First, News & Catalysts, risk warnings, and provider status.
4. If directional signals are enabled, review the separate Directional Signals section/report.
5. Open the health report if anything looks stale or missing.

## Main Commands

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
python3 -m projects.alphahunter.automation.run_premarket --health-check-only
scripts/alphahunter_validate.sh --full
```

Qavorel does not execute trades, place orders, or connect to brokers.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
