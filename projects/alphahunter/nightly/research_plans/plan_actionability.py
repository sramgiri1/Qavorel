"""Beginner-friendly actionability labels for research setup cards."""

from __future__ import annotations

from typing import Any


def apply_plan_actionability(card: dict[str, Any]) -> dict[str, Any]:
    updated = dict(card)
    detail = str(updated.get("plan_status_detail") or "")
    signal = str(updated.get("signal") or "").upper()
    setup_family = str(updated.get("setup_family") or "")
    if updated.get("plan_validation_status") == "invalid" or updated.get("plan_status") in {"invalid", "unavailable", "stale", "data_blocked"}:
        label = "Unavailable"
        reason = "Plan levels are not usable from current local data."
    elif detail == "Risk Review Only" or signal in {"SELL_REVIEW", "AVOID"}:
        label = "Risk Review Only"
        reason = "This is a review setup, not a positive entry plan."
    elif setup_family == "risk_review":
        label = "Monitor Only"
        reason = "Risk context dominates timing; review caveats before treating levels as active."
    elif detail == "Entry Zone Active":
        label = "Entry Zone Active"
        reason = "Current price is inside the planned entry zone."
    elif detail == "Wait for Deep Pullback":
        label = "Wait for Deep Pullback"
        reason = "Current price is far above the preferred entry zone."
    elif detail == "Wait for Pullback":
        label = "Wait for Pullback"
        reason = "Current price is above the preferred entry zone."
    elif detail == "Wait for Breakout":
        label = "Wait for Breakout"
        reason = "Trigger price has not been reached."
    elif detail == "Wait for Retest":
        label = "Wait for Retest"
        reason = "Price is above the retest zone."
    elif signal in {"WATCH", "NEEDS_REVIEW"}:
        label = "Monitor Only"
        reason = "Evidence is not strong enough for an active setup."
    else:
        label = "Active Setup"
        reason = "Setup has usable local levels and no geometry blocker."
    updated["plan_actionability_label"] = label
    updated["plan_actionability_reason"] = reason
    updated["active_now_boolean"] = label in {"Active Setup", "Entry Zone Active"}
    updated["actionability_bullets"] = _bullets(label, updated)
    return updated


def _bullets(label: str, card: dict[str, Any]) -> list[str]:
    if label == "Entry Zone Active":
        return ["Current price is inside the entry zone.", "Validate latest price before using the plan."]
    if label == "Wait for Deep Pullback":
        return ["This is not an immediate setup.", "Targets use the planned entry zone.", "Wait for a deeper reset toward support."]
    if label == "Wait for Pullback":
        return ["Wait for price to move closer to support.", "Do not judge reward/risk from current price alone."]
    if label == "Wait for Breakout":
        return ["Wait for the trigger price.", "Volume confirmation should improve on the breakout."]
    if label == "Wait for Retest":
        return ["Wait for prior resistance to act as support.", "Recheck volume on the retest."]
    if label == "Risk Review Only":
        return ["Use recovery and deterioration levels.", "Do not treat this as a positive entry setup."]
    if label == "Monitor Only":
        return ["Keep on watchlist.", "Wait for stronger confirmation."]
    return ["Review setup details.", "Confirm price freshness."]
