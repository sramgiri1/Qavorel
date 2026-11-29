"""Launchd readiness checks for local AlphaHunter runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ._common import file_status, status_from_errors, utc_now


def check_launchd_setup() -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    example = file_status("projects/alphahunter/ops/config/launchd.example.plist", min_size=64)
    docs = file_status("projects/alphahunter/docs/LAUNCHD_SETUP.md", min_size=32)
    user_plist = file_status(Path.home() / "Library" / "LaunchAgents" / "com.alphahunter.premarket.plist", min_size=64)
    stdout_log = file_status("projects/alphahunter/output/automation/launchd_stdout.log", min_size=1, stale_hours=48)
    stderr_log = file_status("projects/alphahunter/output/automation/launchd_stderr.log", min_size=0, stale_hours=48)
    if not example["exists"]:
        errors.append("launchd example plist missing")
    if not docs["exists"]:
        warnings.append("launchd setup documentation missing")
    if not user_plist["exists"]:
        warnings.append("user LaunchAgents plist not installed; this is optional")
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "launchd_example": example,
        "launchd_docs": docs,
        "user_plist": user_plist,
        "stdout_log": stdout_log,
        "stderr_log": stderr_log,
        "warnings": warnings,
        "errors": errors,
    }
