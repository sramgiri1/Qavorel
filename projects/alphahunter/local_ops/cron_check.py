"""Cron readiness checks for local AlphaHunter runs."""

from __future__ import annotations

from typing import Any

from ._common import file_status, resolve_path, status_from_errors, utc_now


def check_cron_setup() -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    cron_example = file_status("projects/alphahunter/ops/config/cron.example.txt", min_size=32)
    wrapper_candidates = [
        file_status("run_alphahunter_premarket.sh", min_size=32),
        file_status("projects/alphahunter/ops/run_local_premarket.sh.example", min_size=32),
    ]
    cron_log = file_status("projects/alphahunter/output/automation/cron.log", min_size=1, stale_hours=48)
    if not cron_example["exists"]:
        errors.append("cron example is missing")
    if not wrapper_candidates[0]["exists"]:
        warnings.append("user cron wrapper run_alphahunter_premarket.sh not found; copy the example before installing cron")
    if not cron_log["exists"]:
        warnings.append("cron log missing; this is expected until cron has run")
    elif cron_log["stale"]:
        warnings.append("cron log exists but appears stale")
    return {
        "generated_at": utc_now(),
        "status": status_from_errors(warnings, errors),
        "cron_example": cron_example,
        "user_wrapper": wrapper_candidates[0],
        "example_wrapper": wrapper_candidates[1],
        "cron_log": cron_log,
        "guidance": str(resolve_path("projects/alphahunter/docs/CRON_SETUP.md")),
        "warnings": warnings,
        "errors": errors,
    }
