"""Check expected Qavorel reports and freshness."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.branding.brand_migration import env_bool

from ._common import file_status, status_from_errors, utc_now


BASE_REPORTS = {
    "latest_report_md": "projects/alphahunter/output/nightly/latest_report.md",
    "latest_report_json": "projects/alphahunter/output/nightly/latest_report.json",
    "top_25_json": "projects/alphahunter/output/nightly/top_25.json",
    "digest_html": "projects/alphahunter/output/automation/digests/latest_email_digest.html",
    "digest_text": "projects/alphahunter/output/automation/digests/latest_email_digest.txt",
    "digest_json": "projects/alphahunter/output/automation/digests/latest_email_digest.json",
    "health_md": "projects/alphahunter/output/ops/latest_health.md",
    "health_json": "projects/alphahunter/output/ops/latest_health.json",
    "provider_validation_md": "projects/alphahunter/output/nightly/provider_logs/latest_provider_validation.md",
    "news_report_md": "projects/alphahunter/output/nightly/news/latest_news_report.md",
    "alerts_md": "projects/alphahunter/output/nightly/alerts/latest_alerts.md",
    "triage_md": "projects/alphahunter/output/nightly/triage/latest_triage_report.md",
    "outcome_md": "projects/alphahunter/output/nightly/outcomes/latest_outcome_report.md",
    "backtest_md": "projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md",
    "sector_watchlists_md": "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.md",
    "freshness_md": "projects/alphahunter/output/nightly/freshness/latest_freshness.md",
}


def check_reports(*, directional_signals_enabled: bool | None = None, stale_hours: float = 30) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    reports = dict(BASE_REPORTS)
    if directional_signals_enabled is None:
        directional_signals_enabled = env_bool("ALPHAHUNTER_DIRECTIONAL_SIGNALS", default=False)
    if directional_signals_enabled:
        reports["directional_signals_md"] = "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md"
        reports["signal_calibration_md"] = "projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_report.md"
    statuses = {name: file_status(path, min_size=16, stale_hours=stale_hours) for name, path in reports.items()}
    for name, status in statuses.items():
        if not status["exists"]:
            warnings.append(f"missing report: {name}")
        elif status["stale"]:
            warnings.append(f"stale or too-small report: {name}")
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "directional_signals_checked": bool(directional_signals_enabled),
        "reports": statuses,
        "warnings": warnings,
        "errors": errors,
    }
