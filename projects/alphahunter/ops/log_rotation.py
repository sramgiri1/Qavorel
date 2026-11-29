"""Local log rotation for AlphaHunter operational files."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path


def rotate_logs(config: dict[str, Any]) -> dict[str, Any]:
    rotation = config.get("log_rotation", {})
    if not rotation.get("enabled", True):
        return {"status": "disabled", "rotated": [], "removed": [], "warnings": [], "errors": []}
    max_bytes = int(float(rotation.get("max_log_file_mb", 10)) * 1024 * 1024)
    automation_dir = resolve_path(config.get("paths", {}).get("automation_output_dir", "projects/alphahunter/output/automation"))
    paths = [
        automation_dir / "cron.log",
        automation_dir / "cron_health.log",
    ]
    rotated: list[str] = []
    for path in paths:
        if path.exists() and path.stat().st_size > max_bytes:
            rotated_path = path.with_suffix(path.suffix + ".1")
            if rotated_path.exists():
                rotated_path.unlink()
            path.replace(rotated_path)
            path.write_text("", encoding="utf-8")
            rotated.append(str(rotated_path))
    removed = _remove_old_ops_history(config)
    return {"status": "healthy", "rotated": rotated, "removed": removed, "warnings": [], "errors": []}


def _remove_old_ops_history(config: dict[str, Any]) -> list[str]:
    max_days = float(config.get("log_rotation", {}).get("max_history_days", 45))
    cutoff = datetime.now(timezone.utc).timestamp() - max_days * 86400
    removed: list[str] = []
    for directory_value in [
        config.get("output", {}).get("history_dir", "projects/alphahunter/output/ops/history"),
        "projects/alphahunter/output/ops/failures",
    ]:
        directory = resolve_path(directory_value)
        if not directory.exists():
            continue
        for path in directory.iterdir():
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed.append(str(path))
    return removed
