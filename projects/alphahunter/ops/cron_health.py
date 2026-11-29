"""Cron setup health helper."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path


def check_cron_health(config: dict[str, Any]) -> dict[str, Any]:
    example = resolve_path("projects/alphahunter/ops/config/cron.example.txt")
    automation_dir = resolve_path(config.get("paths", {}).get("automation_output_dir", "projects/alphahunter/output/automation"))
    cron_log = Path(automation_dir) / "cron.log"
    warnings = []
    if not cron_log.exists():
        warnings.append("cron log not found; cron may not be configured yet")
    return {
        "status": "warning" if warnings else "healthy",
        "cron_example_exists": example.exists(),
        "cron_log_exists": cron_log.exists(),
        "warnings": warnings,
        "errors": [] if example.exists() else ["cron example missing"],
    }
