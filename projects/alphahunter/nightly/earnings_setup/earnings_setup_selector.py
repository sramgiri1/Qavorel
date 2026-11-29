"""Selection helpers for earnings setup candidates."""

from __future__ import annotations

from typing import Any


def full_setup_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in candidates if row.get("setup_engine_status") == "full"]


def sandbox_eligible_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in candidates if row.get("setup_engine_status") == "full" and row.get("final_action") in {"sandbox_preview_eligible", "sandbox_place_eligible"}]
