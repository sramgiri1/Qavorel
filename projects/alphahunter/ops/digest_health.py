"""Health checks for the M12 polished digest outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.automation.digest.digest_safety import find_banned_language

from .ops_types import DigestHealthResult
from .run_monitor import read_json


def check_digest_health(config: dict[str, Any]) -> DigestHealthResult:
    digest_dir = resolve_path(config.get("paths", {}).get("digest_output_dir", "projects/alphahunter/output/automation/digests"))
    html = Path(digest_dir) / "latest_email_digest.html"
    text = Path(digest_dir) / "latest_email_digest.txt"
    json_path = Path(digest_dir) / "latest_email_digest.json"
    automation_dir = resolve_path(config.get("paths", {}).get("automation_output_dir", "projects/alphahunter/output/automation"))
    automation_log = read_json(Path(automation_dir) / "latest_automation_log.json")
    warnings: list[str] = []
    errors: list[str] = []
    if not html.exists():
        errors.append("HTML digest missing")
    elif html.stat().st_size < 200:
        errors.append("HTML digest too small")
    if not text.exists():
        errors.append("plain-text digest missing")
    elif text.stat().st_size < 100:
        errors.append("plain-text digest too small")
    else:
        text_value = text.read_text(encoding="utf-8", errors="replace")
        if "{\"" in text_value:
            warnings.append("plain-text digest may contain raw JSON")
        if find_banned_language(text_value):
            errors.append("digest contains blocked language")
    if not json_path.exists():
        errors.append("digest JSON missing")
    safety = automation_log.get("digest_safety_status")
    if safety and safety != "passed":
        errors.append("digest safety check failed")
    status = "failed" if errors else ("warning" if warnings else "healthy")
    return DigestHealthResult(status=status, html_exists=html.exists(), text_exists=text.exists(), json_exists=json_path.exists(), safety_status=safety, warnings=warnings, errors=errors)
