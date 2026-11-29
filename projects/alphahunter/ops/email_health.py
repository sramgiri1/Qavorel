"""Email delivery health checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .ops_types import EmailHealthResult
from .run_monitor import read_json
from .statuses import NO_EMAIL_EXPECTED_STATUSES


def check_email_health(config: dict[str, Any]) -> EmailHealthResult:
    automation_dir = resolve_path(config.get("paths", {}).get("automation_output_dir", "projects/alphahunter/output/automation"))
    log = read_json(Path(automation_dir) / "latest_automation_log.json")
    warnings: list[str] = []
    errors: list[str] = []
    email_enabled = bool(log.get("email_enabled", True))
    email_sent = bool(log.get("email_sent"))
    email_dry_run = bool(log.get("email_dry_run"))
    email_error = log.get("email_error")
    status = "unknown"
    if email_sent:
        status = "healthy"
    elif str(log.get("status") or "") in NO_EMAIL_EXPECTED_STATUSES and not email_error:
        status = "healthy"
    elif email_dry_run:
        status = "warning"
        warnings.append("email dry run")
    elif not email_enabled:
        status = "warning"
        warnings.append("email disabled")
    elif email_error:
        status = "failed"
        errors.append("email delivery error")
    elif config.get("email_health", {}).get("require_email_sent_on_success", True) and log.get("status") == "success":
        status = "failed"
        errors.append("email required but not sent")
    else:
        status = "warning"
        warnings.append("email was not sent")
    return EmailHealthResult(
        status=status,
        email_sent=email_sent,
        email_dry_run=email_dry_run,
        email_error=email_error,
        html_sent=bool(log.get("email_html_sent")),
        plain_text_fallback_included=bool(log.get("plain_text_fallback_included")),
        warnings=warnings,
        errors=errors,
    )
