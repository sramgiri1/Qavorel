# Qavorel Failure Recovery Playbook

## No Email Received

- Symptom: no pre-market digest.
- Inspect: `projects/alphahunter/output/automation/latest_automation_log.json`
- Likely cause: SMTP env vars, skipped trading day, scanner failure, or digest failure.
- Fix: `python3 -m projects.alphahunter.automation.run_premarket --send-digest-test`

## Scanner Failed

- Inspect: `projects/alphahunter/output/nightly/run_log.json`
- Fix: `python3 -m projects.alphahunter.nightly.run`

## FMP Failed

- Inspect: `projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.md`
- Fix: verify `QAVOREL_FMP_API_KEY` is present in `.env`.

## yfinance Fallback Failed

- Inspect: provider validation and run log.
- Fix: rerun later; provider availability can be intermittent.

## HTML Digest Missing

- Inspect: `projects/alphahunter/output/automation/digests/`
- Fix: `python3 -m projects.alphahunter.automation.run_premarket --preview-digest`

## Cron Did Not Run

- Inspect: `projects/alphahunter/output/automation/cron.log`
- Fix: compare crontab with `projects/alphahunter/docs/CRON_SETUP.md`.

## Stale Lock Exists

- Inspect: `projects/alphahunter/output/ops/locks/alphahunter.lock`
- Fix: `python3 -m projects.alphahunter.automation.run_premarket --clear-stale-lock`

## Reports Are Stale

- Inspect: `projects/alphahunter/output/ops/latest_health.md`
- Fix: `python3 -m projects.alphahunter.automation.run_premarket --force`

## Directional Signals Not Showing

- Inspect: `projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md`
- Fix: `QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals`
- Email requires `--include-directional-signals-in-email`.

## News/Catalysts Missing

- Inspect: `projects/alphahunter/output/nightly/news/latest_news_report.md`
- Fix: `python3 -m projects.alphahunter.nightly.run --news-only`

## Backtest Low Sample Warning

- Inspect: `projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md`
- Fix: keep running daily until more outcome windows complete.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
