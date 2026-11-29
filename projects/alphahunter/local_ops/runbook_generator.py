"""Generate practical Qavorel local runbook documents."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, PRODUCT_LEGACY_NAME, brand_text

from ._common import ALPHAHUNTER_DIR, status_from_errors, utc_now, write_markdown


DOCS: dict[str, str] = {
    "LOCAL_RUNBOOK.md": """# AlphaHunter Local Runbook

Use this Mac-local workflow for daily AlphaHunter operation.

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

AlphaHunter does not execute trades, place orders, or connect to brokers.
""",
    "COMMAND_CHEAT_SHEET.md": """# AlphaHunter Command Cheat Sheet

Helper scripts use `ALPHAHUNTER_PYTHON_BIN` when set and default to `python3`.

Normal daily run:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

Force run:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Preview email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

Send test email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --send-digest-test
```

Health check:

```bash
python3 -m projects.alphahunter.automation.run_premarket --health-check-only
```

Backtest only:

```bash
python3 -m projects.alphahunter.nightly.run --backtest-only
```

Directional signals:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Directional signals in email preview:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Directional signals test email:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

Use the directional `signals-only`, preview, and test-email commands for low-FMP-usage verification. They read existing local outputs and should not spend provider calls.

Final validation:

```bash
scripts/alphahunter_validate.sh --full
```
""",
    "DAILY_USE_CHECKLIST.md": """# AlphaHunter Daily Use Checklist

## Before Market Open

1. Confirm email arrived.
2. Check Smart Alerts.
3. Check Directional Signals if enabled.
4. Check Review Queue.
5. Check News & Catalysts.
6. Check High Risk/Data Issues.
7. Check Provider Health.
8. Check Backtest Snapshot.
9. Check Health Report if anything looks wrong.

## After Market Close

1. Let outcome tracking update on next run.
2. Review weak outcomes.
3. Review calibration warnings.
4. Adjust universe only if needed.
""",
    "FAILURE_RECOVERY_PLAYBOOK.md": """# AlphaHunter Failure Recovery Playbook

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
- Fix: verify `ALPHAHUNTER_FMP_API_KEY` is present in `.env`.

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
- Fix: `ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals`
- Email requires `--include-directional-signals-in-email`.

## News/Catalysts Missing

- Inspect: `projects/alphahunter/output/nightly/news/latest_news_report.md`
- Fix: `python3 -m projects.alphahunter.nightly.run --news-only`

## Backtest Low Sample Warning

- Inspect: `projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md`
- Fix: keep running daily until more outcome windows complete.
""",
    "CONFIGURATION_GUIDE.md": """# AlphaHunter Configuration Guide

Use `.env` for local secrets and never commit it.

Required or useful variables:

```bash
ALPHAHUNTER_FMP_API_KEY=your_key_here
ALPHAHUNTER_FINNHUB_API_KEY=
ALPHAHUNTER_EMAIL_TO=
ALPHAHUNTER_EMAIL_FROM=
ALPHAHUNTER_SMTP_HOST=
ALPHAHUNTER_SMTP_PORT=
ALPHAHUNTER_SMTP_USERNAME=
ALPHAHUNTER_SMTP_PASSWORD=
ALPHAHUNTER_DIRECTIONAL_SIGNALS=false
```

Config files live under:

- `projects/alphahunter/nightly/config/`
- `projects/alphahunter/automation/config/`
- `projects/alphahunter/ops/config/`

Directional signals are disabled by default in nightly config. Enable them only with the env flag or CLI flag.
""",
    "CRON_SETUP.md": """# AlphaHunter Cron Setup

1. Copy `projects/alphahunter/ops/run_local_premarket.sh.example` to `run_alphahunter_premarket.sh`.
2. Edit the repo path.
3. Make it executable:

```bash
chmod +x run_alphahunter_premarket.sh
```

4. Add a cron entry similar to:

```cron
30 8 * * 1-5 /path/to/repo/run_alphahunter_premarket.sh >> /path/to/repo/projects/alphahunter/output/automation/cron.log 2>&1
```

Do not install cron from tests or scripts automatically.
""",
    "LAUNCHD_SETUP.md": """# AlphaHunter Launchd Setup

Launchd is the Mac-native alternative to cron.

```bash
cp projects/alphahunter/ops/config/launchd.example.plist ~/Library/LaunchAgents/com.alphahunter.premarket.plist
```

Edit placeholder paths in the copied plist before loading it manually. AlphaHunter scripts load `.env`; launchd itself does not.

Do not run `launchctl` until paths are correct.
""",
    "REPORTS_GUIDE.md": """# AlphaHunter Reports Guide

- `projects/alphahunter/output/nightly/latest_report.md`: compact nightly scanner report.
- `projects/alphahunter/output/automation/digests/latest_email_digest.html`: polished email digest.
- `projects/alphahunter/output/nightly/alerts/latest_alerts.md`: Smart Alerts.
- `projects/alphahunter/output/nightly/triage/latest_triage_report.md`: review buckets and queue.
- `projects/alphahunter/output/nightly/outcomes/latest_outcome_report.md`: tracked outcomes.
- `projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md`: lightweight rule validation.
- `projects/alphahunter/output/nightly/news/latest_news_report.md`: rule-based catalysts.
- `projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.md`: provider health.
- `projects/alphahunter/output/ops/latest_health.md`: local ops health.
- `projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md`: directional signals when enabled.
""",
    "DIRECTIONAL_SIGNALS_GUIDE.md": """# AlphaHunter Directional Signals Guide

Directional signals are disabled by default.

FMP free tier is restrictive. Prefer local-output workflows for formatting/debugging:

Signals only:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Email preview from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Test email from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

Only run the full scanner when fresh provider data is required:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --directional-signals
```

Signals are research workflow outputs only. AlphaHunter does not execute trades, place orders, connect to brokers, or manage allocation.
""",
}


def generate_runbooks(*, docs_dir: str | Path | None = None) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    target = Path(docs_dir) if docs_dir else ALPHAHUNTER_DIR / "docs"
    target.mkdir(parents=True, exist_ok=True)
    paths = {}
    for filename, text in DOCS.items():
        path = target / filename
        write_markdown(path, _render_doc(text))
        paths[filename] = str(path)
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "docs_dir": str(target),
        "paths": paths,
        "warnings": warnings,
        "errors": errors,
    }


def _render_doc(text: str) -> str:
    rendered = brand_text(text)
    rendered = rendered.replace("ALPHAHUNTER_DIRECTIONAL_SIGNALS", "QAVOREL_DIRECTIONAL_SIGNALS")
    rendered = rendered.replace("ALPHAHUNTER_FMP_API_KEY", "QAVOREL_FMP_API_KEY")
    rendered = rendered.replace("ALPHAHUNTER_FINNHUB_API_KEY", "QAVOREL_FINNHUB_API_KEY")
    rendered = rendered.replace("ALPHAHUNTER_EMAIL_TO", "QAVOREL_EMAIL_TO")
    rendered = rendered.replace("ALPHAHUNTER_EMAIL_FROM", "QAVOREL_EMAIL_FROM")
    rendered = rendered.replace("ALPHAHUNTER_SMTP_HOST", "QAVOREL_SMTP_HOST")
    rendered = rendered.replace("ALPHAHUNTER_SMTP_PORT", "QAVOREL_SMTP_PORT")
    rendered = rendered.replace("ALPHAHUNTER_SMTP_USERNAME", "QAVOREL_SMTP_USERNAME")
    rendered = rendered.replace("ALPHAHUNTER_SMTP_PASSWORD", "QAVOREL_SMTP_PASSWORD")
    rendered = rendered.replace("ALPHAHUNTER_PYTHON_BIN", "QAVOREL_PYTHON_BIN")
    if PRODUCT_LEGACY_NAME not in rendered:
        rendered += (
            "\n## Migration Note\n\n"
            f"{PRODUCT_BRAND} was previously developed under the {PRODUCT_LEGACY_NAME} project name. "
            "Internal package paths and legacy environment variables may still use "
            "`projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.\n"
        )
    return rendered
