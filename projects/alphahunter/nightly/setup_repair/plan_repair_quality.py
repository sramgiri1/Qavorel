"""Quality helpers for plan repair outputs."""

from __future__ import annotations

from typing import Any


def repair_quality_status(candidate: dict[str, Any]) -> dict[str, Any]:
    status = str(candidate.get("plan_repair_status") or "not_run")
    source = str(candidate.get("plan_source") or "saved")
    sandbox_blocked = status in {"repair_needed", "repair_failed"}
    return {
        "plan_repair_status": status,
        "plan_source": source,
        "sandbox_blocked_by_plan_repair": sandbox_blocked,
        "reason": candidate.get("plan_repair_reason"),
    }
