# Qavorel Pre-market Email Automation

This automation runs Qavorel before market open and can email the latest market brief and research setup reports.

Migration note: Qavorel was previously developed under the AlphaHunter project name. Existing `projects.alphahunter` commands and legacy `ALPHAHUNTER_*` variables remain supported; use `QAVOREL_*` for new local configuration.

This is intentionally small:

- Check whether today is a US trading day.
- Run the M1 scanner command.
- Verify scanner outputs exist.
- Render an email body from the latest report.
- Send through SMTP using environment variables.
- Write structured automation logs.

It does not build a dashboard, broker integration, backtesting, earnings intelligence, or any trade execution path.

## Dependency on M1

M2 expects the M1 scanner at:

```text
projects/alphahunter/nightly/
```

The scanner should generate:

```text
projects/alphahunter/output/nightly/latest_report.md
projects/alphahunter/output/nightly/latest_report.json
projects/alphahunter/output/nightly/top_25.json
projects/alphahunter/output/nightly/run_log.json
```

## Manual Run

From the repository root:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

If your environment uses `python3` instead of `python`, either run:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

or edit `scanner_command` in `config/automation_config.example.json`.

Direct script execution also works:

```bash
python3 projects/alphahunter/automation/run_premarket.py
```

## Dry Run

Dry-run mode checks config and trading-day logic, writes an automation log, and does not run the scanner or send email.

```bash
python3 -m projects.alphahunter.automation.run_premarket --dry-run
```

## Force Run

Force mode bypasses weekend and holiday skips:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --provider-mode cache-first --max-runtime-minutes 10 --max-fmp-calls 25 --progress
```

`--force` may run live providers. For FMP free-tier safety, prefer `--provider-mode cache-first` with a runtime limit and FMP call budget. Use `--provider-mode yfinance-only` when FMP is slow or exhausted.

Send the latest saved digest without invoking the scanner:

```bash
python3 -m projects.alphahunter.automation.run_premarket --skip-scanner-use-latest
```

Runtime guardrails write:

- `projects/alphahunter/output/automation/heartbeat.json`
- `projects/alphahunter/output/nightly/scanner_heartbeat.json`
- `projects/alphahunter/output/nightly/provider_logs/provider_runtime_events.json`
- `projects/alphahunter/output/nightly/provider_logs/fmp_budget_usage.json`
- `projects/alphahunter/output/nightly/provider_logs/provider_cache_activity.json`

## Test Email

Test-email mode does not run the scanner. It sends a basic SMTP test message when email env vars are configured.

```bash
python3 -m projects.alphahunter.automation.run_premarket --test-email
```

To validate without sending:

```bash
python3 -m projects.alphahunter.automation.run_premarket --test-email --dry-run
```

## Skip Email

Run scanner and write logs but do not send email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --skip-email
```

## M12 Polished Email Digest

M12 adds an HTML-first digest for the pre-market email while keeping every Markdown and JSON report on disk. The digest is intentionally compact: it summarizes run health, Smart Alerts, the review queue, new entrants, rising candidates, confirmed watchlist names, high-risk warnings, weak outcome warnings, upcoming earnings watch, the lightweight backtest snapshot, provider quality, and paths to the full reports.

The digest is not a dashboard and does not change scanner logic. It only presents existing M1-M11 outputs in a cleaner email format.

Digest files are written to:

```text
projects/alphahunter/output/automation/digests/latest_email_digest.html
projects/alphahunter/output/automation/digests/latest_email_digest.txt
projects/alphahunter/output/automation/digests/latest_email_digest.json
projects/alphahunter/output/automation/digests/previews/latest_preview.html
```

Preview the digest without sending:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

Send a test digest email using existing scanner outputs:

```bash
python3 -m projects.alphahunter.automation.run_premarket --send-digest-test
```

Run the normal pre-market flow:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Send plain text only:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --plain-text-email
```

Disable the HTML digest and use the legacy plain-text report path:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --disable-html-digest
```

Open the local preview:

```bash
open projects/alphahunter/output/automation/digests/previews/latest_preview.html
```

The HTML email uses inline CSS, no remote assets, no JavaScript, and a plain-text fallback via multipart email. Safety checks require the digest disclaimer, block recommendation-style language outside the allowed disclaimer, and check rendered output for configured secret values. The email is kept short; full detail remains in the linked local reports.

## M13 Operational Monitoring

M13 adds local Mac reliability checks around the pre-market automation. It writes health reports, prevents overlapping runs with a lock file, detects stale reports, checks provider/email/digest health, supports bounded retry helpers, can send failure notifications through the existing emailer, and rotates local ops logs.

Health report outputs:

```text
projects/alphahunter/output/ops/latest_health.json
projects/alphahunter/output/ops/latest_health.md
projects/alphahunter/output/ops/latest_ops_summary.json
```

Normal pre-market run:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

Force run:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Health check only:

```bash
python3 -m projects.alphahunter.automation.run_premarket --health-check-only
```

Clear stale lock:

```bash
python3 -m projects.alphahunter.automation.run_premarket --clear-stale-lock
```

Rotate logs:

```bash
python3 -m projects.alphahunter.automation.run_premarket --rotate-logs
```

Disable ops monitoring:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --disable-ops-monitoring
```

Open health report:

```bash
open projects/alphahunter/output/ops/latest_health.md
```

Cron and launchd examples are stored in:

```text
projects/alphahunter/ops/config/cron.example.txt
projects/alphahunter/ops/config/launchd.example.plist
projects/alphahunter/ops/run_local_premarket.sh.example
```

Ops monitoring does not install cron or launchd automatically. Edit paths manually before using either scheduler.

## Phase M14 News in Digest

M14 adds a compact `News & Catalysts` section to the polished email digest. The section reads:

```text
projects/alphahunter/output/nightly/news/latest_news_summary.json
projects/alphahunter/output/nightly/news/latest_catalysts.json
```

The digest shows the highest-materiality catalyst records, risk catalyst records, manual news review flags, source/publisher, article age, and URL when the provider supplies one. It keeps the email concise and links to the full report:

```text
projects/alphahunter/output/nightly/news/latest_news_report.md
```

Preview the digest with news:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

News classification is deterministic and may be incomplete. The email section is for research workflow prioritization only and is not investment advice.

## Phase M15

Directional Signals can be included in the polished digest, but only with explicit opt-in. The scanner can generate signal files locally when `--directional-signals` or `QAVOREL_DIRECTIONAL_SIGNALS=true` is used. The email still omits those signals unless `--include-directional-signals-in-email` is also passed.

FMP free tier is restrictive. For formatting/debugging, generate signals from existing local outputs and preview or test the digest from those files. `--preview-digest` and `--send-digest-test` do not run the scanner and should not spend FMP calls.

Generate signals from local outputs:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Preview email without directional signals:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

Preview email with directional signals:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Send a test digest with directional signals:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

M17C keeps the email short and moves full detail into a local interactive report:

```text
projects/alphahunter/output/automation/digests/latest_interactive_report.html
```

The email includes Today’s Summary, Top Directional Signals, Sector Highlights, Review First - Top 5, Data & Provider Status, Backtest Snapshot, and links to the interactive report and main Markdown report. Full sector tables, full review details, full report links, risk/data-quality details, news, outcomes, and provider freshness details live in the interactive report tabs.

Preview both the short email and full local report:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Preview only the short email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest --preview-email-only
```

Regenerate the interactive report preview:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-interactive-report --directional-signals --include-directional-signals-in-email
```

If directional signals are generated locally but not explicitly enabled for email, the digest adds a short note that they were omitted.

Directional signal labels are research workflow outputs only. The automation does not execute trades, place orders, connect to brokers, create order tickets, or manage allocation.

## Phase M16

M16 adds final local production polish for daily Mac use. The main entry point is:

```bash
scripts/alphahunter_validate.sh --quick
```

Helper scripts:

```bash
scripts/alphahunter_run_now.sh
scripts/alphahunter_preview_email.sh
scripts/alphahunter_test_email.sh
scripts/alphahunter_health.sh
scripts/alphahunter_backtest_only.sh
scripts/alphahunter_signals_only.sh
```

Runbook docs are under:

```text
projects/alphahunter/docs/
```

Key docs:

- `LOCAL_RUNBOOK.md`
- `COMMAND_CHEAT_SHEET.md`
- `DAILY_USE_CHECKLIST.md`
- `FAILURE_RECOVERY_PLAYBOOK.md`
- `CONFIGURATION_GUIDE.md`
- `CRON_SETUP.md`
- `LAUNCHD_SETUP.md`
- `REPORTS_GUIDE.md`
- `DIRECTIONAL_SIGNALS_GUIDE.md`

Validation and readiness outputs are written to:

```text
projects/alphahunter/output/local_ops/
```

## SMTP Environment Variables

Set these before sending real email:

```bash
export QAVOREL_EMAIL_TO="your_email@example.com"
export QAVOREL_EMAIL_FROM="scanner@example.com"
export QAVOREL_SMTP_HOST="smtp.gmail.com"
export QAVOREL_SMTP_PORT="587"
export QAVOREL_SMTP_USERNAME="scanner@example.com"
export QAVOREL_SMTP_PASSWORD="use_app_password_or_secret_manager"
```

Do not store SMTP passwords in config files. Use app passwords or a secret manager where appropriate.

## Cron Setup

Example cron file:

```text
projects/alphahunter/automation/config/cron.example.txt
```

Basic local cron:

```cron
30 8 * * 1-5 cd /path/to/repo && /path/to/python3 -m projects.alphahunter.automation.run_premarket >> projects/alphahunter/output/automation/cron.log 2>&1
```

Cron depends on the machine being awake and the machine timezone matching the intended schedule. For cloud deployment later, use GitHub Actions, Render cron, Railway cron, AWS EventBridge, or a similar scheduler.

## Logs

Automation logs are written to:

```text
projects/alphahunter/output/automation/latest_automation_log.json
projects/alphahunter/output/automation/automation_log_{timestamp}.json
```

Logs include trading-day status, scanner command result, report paths, email status, warnings, and errors. SMTP passwords are not written to logs.

## Market Holidays

M2 uses a simple JSON holiday file:

```text
projects/alphahunter/automation/config/market_holidays.example.json
```

Update it annually. A proper market-calendar dependency can replace this in a later hardening phase.

## Failure Behavior

If today is not a trading day, the runner writes a skipped log and exits cleanly.

If the scanner fails, the runner writes the failure to the automation log and can send a failure email if configured.

If email delivery fails, the scanner output remains on disk and the email error is recorded in the automation log.

## Not Investment Advice

Emails and reports are research workflow outputs only. They are not investment instructions.

Required email disclaimer:

```text
This scanner output is for research purposes only and is not investment advice. It does not recommend buying, selling, or holding any security. Scores are based on available data and may be incomplete or incorrect.
```

## Tests

Tests use mocked commands and dry-run email paths. They do not send real email, require SMTP credentials, fetch live data, or require yfinance.

```bash
python3 -m unittest discover projects/alphahunter/automation/tests
```

## M16B Email Layout

The digest now leads with a workflow-oriented layout:

1. Executive Summary
2. Directional Signal Summary when explicitly included
3. Sector & Catalyst Watchlists
4. Review First
5. Smart Alerts
6. Data Freshness & Provider Quality
7. News & Catalysts
8. High-Risk / Data Quality Warnings
9. Outcomes and Backtest
10. Full Reports

Preview and test-email flows read existing local outputs and should not call FMP:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

FMP free tier is restrictive. Use the local-output preview/test flow for formatting and report hygiene checks.

## M17 Calibrated Signals In Email

When directional signals are explicitly included, the digest now shows Calibration v2 metadata from local outputs:

- signal changes after calibration
- evidence score
- data reliability score
- original signal when changed
- calibration distribution warnings when present

Preview with calibrated signals:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

The digest renderer does not call FMP or refresh provider caches.

## Next Phase

Phase M13 should add operational monitoring for the local Mac setup: stale report detection, provider health checks, overlapping-run locks, retry behavior, failure emails, and log rotation.
