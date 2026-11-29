"""Read recent AlphaHunter automation and scanner logs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .ops_types import StepStatus
from .statuses import SUCCESS_STATUSES


def read_json(path: str | Path) -> dict[str, Any]:
    path = resolve_path(path)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def monitor_run(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    automation_log = read_json(Path(resolve_path(paths.get("automation_output_dir", "projects/alphahunter/output/automation"))) / "latest_automation_log.json")
    nightly_log = read_json(Path(resolve_path(paths.get("nightly_output_dir", "projects/alphahunter/output/nightly"))) / "run_log.json")
    scanner_status = "success" if automation_log.get("scanner_success") else automation_log.get("status", "unknown")
    if automation_log.get("status") in {"scanner_failed", "failed", "email_failed"}:
        scanner_status = automation_log.get("status")
    step = StepStatus(
        step_name="automation",
        status=str(automation_log.get("status") or "unknown"),
        started_at=automation_log.get("started_at"),
        finished_at=automation_log.get("finished_at"),
        duration_seconds=automation_log.get("scanner_duration_seconds"),
        errors=list(automation_log.get("errors") or []),
        warnings=list(automation_log.get("warnings") or []),
    )
    return {
        "automation_log": automation_log,
        "nightly_run_log": nightly_log,
        "scanner_status": scanner_status,
        "automation_status": step.status,
        "failed_step": step.status if step.status not in SUCCESS_STATUSES else None,
        "step": step.to_dict(),
        "warnings": step.warnings,
        "errors": step.errors,
    }
