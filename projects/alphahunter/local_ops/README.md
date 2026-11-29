# Qavorel Local Ops

This is the local production polish layer for Qavorel daily use on a Mac. It adds setup checks, config audit, command validation, report checks, provider/email checks, cron and launchd checks, production readiness summaries, helper scripts, and practical runbook docs.

Migration note: Qavorel was previously developed under the AlphaHunter project name. Internal package paths, output paths, scripts, and legacy `ALPHAHUNTER_*` environment variables remain available for compatibility during the transition.

It does not change scanner scoring, Brain v2, Smart Alerts, triage, news/catalysts, backtests, directional signal logic, or any provider mapping. It does not execute trades, place orders, connect to brokers, or install cron/launchd jobs automatically.

## Main Validation

```bash
scripts/alphahunter_validate.sh --quick
scripts/alphahunter_validate.sh --full
scripts/alphahunter_validate.sh --full --with-directional-signals
```

Validation writes:

```text
projects/alphahunter/output/local_ops/latest_validation_report.json
projects/alphahunter/output/local_ops/latest_validation_report.md
```

## Helper Scripts

```bash
scripts/alphahunter_run_now.sh
scripts/alphahunter_preview_email.sh
scripts/alphahunter_test_email.sh
scripts/alphahunter_health.sh
scripts/alphahunter_backtest_only.sh
scripts/alphahunter_signals_only.sh
```

Scripts load `.env` when present, avoid printing secrets, and use existing Qavorel commands through the compatible `projects.alphahunter` namespace.

## Checks

- `setup_check.py`: local structure, `.env`, scripts, config presence, writable output.
- `config_audit.py`: JSON validity, required keys, plausible output dirs, secret-like value detection.
- `command_check.py`: command availability and optional expensive command validation.
- `report_check.py`: report existence, size, and freshness.
- `email_check.py`: email env presence and latest automation email status.
- `provider_check.py`: provider env presence and latest provider validation status.
- `cron_check.py`: cron example, optional wrapper/log freshness.
- `launchd_check.py`: launchd example, docs, optional user plist/logs.
- `validation_runner.py`: orchestrates final validation.
- `production_summary.py`: readiness summary.
- `runbook_generator.py`: regenerates local runbook docs.

## Docs

Runbook docs live under:

```text
projects/alphahunter/docs/
```

Start with:

- `LOCAL_RUNBOOK.md`
- `COMMAND_CHEAT_SHEET.md`
- `DAILY_USE_CHECKLIST.md`
- `FAILURE_RECOVERY_PLAYBOOK.md`
- `CONFIGURATION_GUIDE.md`

## Directional Signals

Directional signals remain disabled by default. Use:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Email inclusion still requires:

```bash
--include-directional-signals-in-email
```
