"""Detect stale or missing Qavorel outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .ops_types import StaleReportResult


OPTIONAL_OUTPUT_NAMES = [
    "provider_logs/latest_provider_validation.json",
    "alerts/latest_alerts.json",
    "triage/latest_triage_summary.json",
    "outcomes/latest_outcome_summary.json",
    "backtests/latest_lightweight_backtest_summary.json",
]


def detect_stale_reports(config: dict[str, Any], *, now: datetime | None = None) -> StaleReportResult:
    now = now or datetime.now(timezone.utc)
    max_age = float(config.get("staleness", {}).get("max_report_age_hours", 24))
    files: list[dict[str, Any]] = []
    missing_required: list[str] = []
    stale_required: list[str] = []
    for group, paths in config.get("required_outputs", {}).items():
        for value in paths:
            record = _file_record(value, now, max_age, required=True, group=group)
            files.append(record)
            if not record["exists"]:
                missing_required.append(record["path"])
            elif record["stale"]:
                stale_required.append(record["path"])
    for value in _optional_outputs(config):
        files.append(_file_record(value, now, max_age, required=False, group="optional"))
    errors = []
    warnings = []
    if missing_required:
        errors.append("required output missing")
    if stale_required:
        errors.append("required output stale")
    for record in files:
        if not record["required"] and record["exists"] and record["stale"]:
            warnings.append(f"optional output issue: {record['path']}")
    status = "failed" if errors else ("warning" if warnings else "healthy")
    return StaleReportResult(status=status, files=files, missing_required_outputs=missing_required, stale_required_outputs=stale_required, warnings=warnings, errors=errors)


def _optional_outputs(config: dict[str, Any]) -> list[str]:
    nightly_dir = str(config.get("paths", {}).get("nightly_output_dir") or "projects/alphahunter/output/nightly")
    return [str(Path(nightly_dir) / name) for name in OPTIONAL_OUTPUT_NAMES]


def _file_record(value: str, now: datetime, max_age: float, *, required: bool, group: str) -> dict[str, Any]:
    path = resolve_path(value)
    exists = path.exists()
    modified_at = None
    age_hours = None
    stale = False
    if exists:
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        modified_at = modified.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        age_hours = (now - modified).total_seconds() / 3600
        stale = age_hours > max_age
    return {
        "path": str(path),
        "group": group,
        "required": required,
        "exists": exists,
        "modified_at": modified_at,
        "age_hours": age_hours,
        "stale": stale,
        "severity": "failed" if required and (not exists or stale) else ("warning" if not exists or stale else "healthy"),
    }
