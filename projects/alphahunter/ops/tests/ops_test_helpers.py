from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def make_ops_config(tempdir: str) -> dict:
    temp = Path(tempdir)
    nightly = temp / "nightly"
    automation = temp / "automation"
    digests = automation / "digests"
    providers = nightly / "provider_logs"
    ops = temp / "ops"
    for directory in [nightly, automation, digests, providers, ops / "history", ops / "locks", ops / "logs", ops / "failures"]:
        directory.mkdir(parents=True, exist_ok=True)
    required_nightly = [nightly / "latest_report.md", nightly / "latest_report.json", nightly / "top_25.json", nightly / "run_log.json"]
    for path in required_nightly:
        path.write_text("{}" if path.suffix == ".json" else "# Report\n", encoding="utf-8")
    for path in [digests / "latest_email_digest.html", digests / "latest_email_digest.txt", digests / "latest_email_digest.json"]:
        path.write_text("<html>digest content long enough</html>" * 20 if path.suffix == ".html" else "digest text content long enough\n" * 20, encoding="utf-8")
    _write_json(automation / "latest_automation_log.json", {"status": "success", "scanner_success": True, "email_sent": True, "email_dry_run": False, "digest_safety_status": "passed", "email_html_sent": True, "plain_text_fallback_included": True, "errors": [], "warnings": []})
    _write_json(providers / "latest_provider_summary.json", {"providers_available": ["fmp", "yfinance"], "tickers_requested": 10, "tickers_failed": 0, "low_quality_count": 0, "provider_conflict_count": 0})
    _write_json(providers / "latest_provider_validation.json", {"validation_status": "passed"})
    return {
        "schema_version": "1.0.0",
        "ops_name": "test_ops",
        "enabled": True,
        "timezone": "America/New_York",
        "paths": {
            "nightly_output_dir": str(nightly),
            "automation_output_dir": str(automation),
            "digest_output_dir": str(digests),
            "provider_logs_dir": str(providers),
            "ops_output_dir": str(ops),
            "lock_dir": str(ops / "locks"),
            "ops_log_dir": str(ops / "logs"),
        },
        "required_outputs": {
            "nightly": [str(path) for path in required_nightly],
            "digest": [str(digests / "latest_email_digest.html"), str(digests / "latest_email_digest.txt"), str(digests / "latest_email_digest.json")],
            "automation": [str(automation / "latest_automation_log.json")],
        },
        "staleness": {"max_report_age_hours": 24, "max_provider_validation_age_hours": 24, "max_digest_age_hours": 24},
        "lock": {"enabled": True, "lock_file": str(ops / "locks" / "alphahunter.lock"), "stale_lock_minutes": 1, "prevent_overlapping_runs": True},
        "retry": {"enabled": True, "max_attempts": 2, "retry_delay_seconds": 0},
        "failure_notification": {"enabled": True, "send_failure_email": True, "max_log_lines": 20},
        "log_rotation": {"enabled": True, "max_log_file_mb": 0.0001, "max_history_days": 45, "compress_old_logs": False},
        "provider_health": {"enabled": True, "require_at_least_one_provider": True, "max_ticker_failure_rate": 0.20, "max_low_quality_rate": 0.35},
        "email_health": {"enabled": True, "require_email_sent_on_success": True},
        "output": {
            "latest_health_json": str(ops / "latest_health.json"),
            "latest_health_md": str(ops / "latest_health.md"),
            "latest_ops_summary_json": str(ops / "latest_ops_summary.json"),
            "history_dir": str(ops / "history"),
        },
    }


def write_config(tempdir: str, config: dict) -> Path:
    path = Path(tempdir) / "ops_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def make_old(path: str | Path, hours: int = 48) -> None:
    old = (datetime.now(timezone.utc) - timedelta(hours=hours)).timestamp()
    Path(path).touch()
    import os

    os.utime(path, (old, old))


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")
