"""Check Qavorel email configuration without exposing secrets."""

from __future__ import annotations

from typing import Any

from ._common import env_presence, file_status, read_json, status_from_errors, utc_now


EMAIL_ENV_KEYS = [
    "ALPHAHUNTER_EMAIL_TO",
    "ALPHAHUNTER_EMAIL_FROM",
    "ALPHAHUNTER_SMTP_HOST",
    "ALPHAHUNTER_SMTP_PORT",
    "ALPHAHUNTER_SMTP_USERNAME",
    "ALPHAHUNTER_SMTP_PASSWORD",
]


def check_email_setup() -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    env_status = env_presence(EMAIL_ENV_KEYS)
    for key, status in env_status.items():
        if status != "present":
            warnings.append(f"email env var missing: {key}")
    automation_log = read_json("projects/alphahunter/output/automation/latest_automation_log.json", {})
    digest = file_status("projects/alphahunter/output/automation/digests/latest_email_digest.html", min_size=64, stale_hours=30)
    email_sent = bool(automation_log.get("email_sent")) if isinstance(automation_log, dict) else False
    email_error = automation_log.get("email_error") if isinstance(automation_log, dict) else None
    if email_error:
        errors.append("latest automation log contains email error")
    if not digest["exists"]:
        warnings.append("latest HTML digest is missing")
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "env": env_status,
        "latest_email_sent": email_sent,
        "latest_email_error_present": bool(email_error),
        "latest_digest": digest,
        "test_email_command": "python -m projects.alphahunter.automation.run_premarket --send-digest-test",
        "warnings": warnings,
        "errors": errors,
    }
