"""Aggregate AlphaHunter local operational health checks."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .cron_health import check_cron_health
from .digest_health import check_digest_health
from .email_health import check_email_health
from .launchd_helper import validate_launchd_template
from .lock_manager import current_lock_status
from .provider_health import check_provider_health
from .run_monitor import monitor_run, read_json
from .stale_report_detector import detect_stale_reports
from .statuses import NO_EMAIL_EXPECTED_STATUSES


def run_health_check(config: dict[str, Any], *, automation_log_override: dict[str, Any] | None = None) -> dict[str, Any]:
    generated_at = _utc_now()
    run = monitor_run(config)
    if automation_log_override is not None:
        run["automation_log"] = automation_log_override
        run["automation_status"] = str(automation_log_override.get("status") or "unknown")
        run["scanner_status"] = "success" if automation_log_override.get("scanner_success") else str(automation_log_override.get("status") or "unknown")
        run["errors"] = list(automation_log_override.get("errors") or [])
        run["warnings"] = list(automation_log_override.get("warnings") or [])
    stale = detect_stale_reports(config)
    provider = check_provider_health(config)
    email = check_email_health(config)
    if automation_log_override is not None:
        email = _email_from_override(automation_log_override)
    digest = check_digest_health(config)
    lock = current_lock_status(config)
    runtime = _runtime_guardrail_status(config)
    cron = check_cron_health(config)
    launchd = validate_launchd_template()
    warnings = _collect("warnings", run, stale.to_dict(), provider.to_dict(), email.to_dict(), digest.to_dict(), lock.to_dict(), runtime, cron, launchd)
    errors = _collect("errors", run, stale.to_dict(), provider.to_dict(), email.to_dict(), digest.to_dict(), lock.to_dict(), runtime, cron, launchd)
    statuses = [
        _normalize(run.get("automation_status")),
        stale.status,
        provider.status,
        email.status,
        digest.status,
        "failed" if lock.status == "stale" else "healthy",
    ]
    overall = _overall_status(statuses)
    if run.get("automation_status") in {"scanner_failed", "failed"}:
        overall = "failed"
    elif email.status == "failed" and stale.status == "healthy":
        overall = "degraded"
    manual_attention = overall in {"degraded", "failed"} or bool(errors)
    return {
        "generated_at": generated_at,
        "overall_status": overall,
        "manual_attention_required": manual_attention,
        "run": run,
        "stale_reports": stale.to_dict(),
        "provider_health": provider.to_dict(),
        "email_health": email.to_dict(),
        "digest_health": digest.to_dict(),
        "lock_status": lock.to_dict(),
        "runtime_guardrails": runtime,
        "cron_health": cron,
        "launchd": launchd,
        "retry_status": {"status": "not_run", "attempts": 0},
        "warnings": warnings,
        "errors": errors,
    }


def _email_from_override(log: dict[str, Any]):
    from .ops_types import EmailHealthResult

    if str(log.get("status") or "") in NO_EMAIL_EXPECTED_STATUSES and not log.get("email_error"):
        status = "healthy"
    else:
        status = "healthy" if log.get("email_sent") else ("warning" if log.get("email_dry_run") else "failed" if log.get("email_error") else "warning")
    return EmailHealthResult(
        status=status,
        email_sent=bool(log.get("email_sent")),
        email_dry_run=bool(log.get("email_dry_run")),
        email_error=log.get("email_error"),
        html_sent=bool(log.get("email_html_sent")),
        plain_text_fallback_included=bool(log.get("plain_text_fallback_included")),
        warnings=[] if status == "healthy" else ["email not confirmed sent"],
        errors=["email delivery error"] if log.get("email_error") else [],
    )


def _overall_status(statuses: list[str]) -> str:
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status == "degraded" for status in statuses):
        return "degraded"
    if any(status == "warning" for status in statuses):
        return "warning"
    if any(status == "unknown" for status in statuses):
        return "warning"
    return "healthy"


def _normalize(status: Any) -> str:
    value = str(status or "unknown")
    if value in {"success", "ok", "test_email_sent", "digest_preview", "already_running", "report_copy_check"}:
        return "healthy"
    if value in {"stale_report_sent"}:
        return "warning"
    if value in {"skipped", "dry_run"}:
        return "warning"
    if value in {"scanner_failed", "failed", "email_failed"}:
        return "failed"
    return value if value in {"healthy", "warning", "degraded", "failed"} else "unknown"


def _collect(key: str, *items: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for item in items:
        item_values = item.get(key)
        if isinstance(item_values, list):
            values.extend(str(value) for value in item_values)
    return values


def _runtime_guardrail_status(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    automation_dir = paths.get("automation_output_dir", "projects/alphahunter/output/automation")
    nightly_dir = paths.get("nightly_output_dir", "projects/alphahunter/output/nightly")
    automation_heartbeat = read_json(Path(resolve_path(automation_dir)) / "heartbeat.json")
    scanner_heartbeat = read_json(Path(resolve_path(nightly_dir)) / "scanner_heartbeat.json")
    provider_runtime = _read_json_any(Path(resolve_path(nightly_dir)) / "provider_logs" / "provider_runtime_events.json")
    fmp_budget = read_json(Path(resolve_path(nightly_dir)) / "provider_logs" / "fmp_budget_usage.json")
    warnings: list[str] = []
    errors: list[str] = []
    if automation_heartbeat.get("status") == "running" and _pid_active(automation_heartbeat.get("pid")):
        warnings.append("automation heartbeat indicates a run may still be active")
    if scanner_heartbeat.get("status") == "running" and _pid_active(scanner_heartbeat.get("pid")):
        warnings.append("scanner heartbeat indicates provider/scanner work may still be active")
    runtime_events = provider_runtime if isinstance(provider_runtime, list) else []
    if any(str(item.get("event_type")) == "fmp_circuit_opened" for item in runtime_events if isinstance(item, dict)):
        warnings.append("FMP circuit breaker opened in latest provider run")
    if fmp_budget.get("requests_skipped_due_to_budget", 0):
        warnings.append("FMP budget skipped live provider calls")
    return {
        "status": "warning" if warnings else "healthy",
        "automation_heartbeat": automation_heartbeat,
        "scanner_heartbeat": scanner_heartbeat,
        "fmp_budget": fmp_budget,
        "warnings": warnings,
        "errors": errors,
    }


def _read_json_any(path: Path) -> Any:
    try:
        import json

        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except Exception:
        return None


def _pid_active(pid: Any) -> bool:
    try:
        import os

        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
