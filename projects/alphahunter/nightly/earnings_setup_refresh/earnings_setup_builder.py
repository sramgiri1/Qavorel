"""Finalize refreshed earnings setup cards."""

from __future__ import annotations

from typing import Any


REQUIRED_SETUP_FIELDS = [
    "ideal_entry_low",
    "ideal_entry_high",
    "target_1",
    "target_2",
    "invalidation_level",
    "reward_risk_target_2",
    "time_horizon",
    "atr_check_label",
    "volume_confirmation_label",
    "relative_strength_label",
]


def finalize_earnings_setup_row(row: dict[str, Any], *, no_hold_through_event: bool, risk_mode: str) -> dict[str, Any]:
    updated = dict(row)
    missing = [field for field in REQUIRED_SETUP_FIELDS if updated.get(field) in (None, "", [], "Unknown")]
    updated["setup_plan_available"] = not missing and updated.get("setup_engine_status") == "full" and updated.get("ohlcv_freshness_status") == "fresh"
    updated["setup_plan_source"] = "earnings_ohlcv_refresh" if updated.get("setup_plan_available") else updated.get("setup_plan_source") or "unavailable"
    updated["plan_source"] = updated["setup_plan_source"]
    updated["setup_plan_freshness_status"] = "fresh" if updated.get("setup_plan_available") else updated.get("setup_plan_freshness_status") or "unavailable"
    updated["event_risk_blocks_order"] = bool(no_hold_through_event)
    updated["production_live_eligible"] = False
    updated["analysis_eligible"] = bool(updated.get("setup_plan_available") or updated.get("liquidity_status") == "passed")
    if updated.get("setup_plan_available"):
        _reanchor_with_quote(updated)
        updated["event_risk_label"] = _event_risk_label(updated, no_hold_through_event, risk_mode)
        updated["event_risk_action"] = _event_risk_action(updated, no_hold_through_event, risk_mode)
        updated["eligible_for_email_main_cards"] = True
        updated["eligible_for_sandbox"] = False
        updated["sandbox_eligible"] = False
    else:
        updated["setup_unavailable_reason"] = updated.get("setup_unavailable_reason") or _reason_from_missing(updated, missing)
        updated["setup_not_available_missing_fields"] = missing or updated.get("setup_not_available_missing_fields") or ["setup plan fields"]
        updated["eligible_for_email_main_cards"] = False
    return updated


def _reanchor_with_quote(row: dict[str, Any]) -> None:
    quote = _num(row.get("final_quote_price") or row.get("current_price"))
    close = _num(row.get("ohlcv_latest_close") or row.get("full_setup_engine_card", {}).get("current_price"))
    if quote is None:
        return
    row["final_quote_price"] = quote
    row["reward_risk_from_entry"] = row.get("reward_risk_target_2")
    inv = _num(row.get("invalidation_level"))
    target = _num(row.get("target_2"))
    if inv is not None and target is not None and quote > inv:
        row["reward_risk_from_current"] = round((target - quote) / (quote - inv), 2) if quote != inv else None
        row["rr_from_current_price_to_target_2"] = row["reward_risk_from_current"]
    low = _num(row.get("ideal_entry_low"))
    high = _num(row.get("ideal_entry_high"))
    if low is not None and high is not None:
        if low <= quote <= high:
            row["readiness_badge"] = "Entry Zone Active"
            row["readiness_status"] = "Entry Zone Active"
        elif inv is not None and quote <= inv:
            row["readiness_badge"] = "Invalidated"
            row["readiness_status"] = "Invalidated"
        elif quote > high:
            row["readiness_badge"] = "Wait for Pullback"
            row["readiness_status"] = "Wait for Pullback"
        else:
            row["readiness_badge"] = "Trigger Pending"
            row["readiness_status"] = "Trigger Pending"
    row["current_price"] = quote


def _event_risk_label(row: dict[str, Any], no_hold: bool, risk_mode: str) -> str:
    if not no_hold:
        return "Hold-through override enabled"
    report_time = str(row.get("report_time") or "unknown")
    if report_time == "afterhours":
        return "Afterhours earnings event risk"
    if report_time == "premarket":
        return "Premarket earnings before next regular session"
    return "Unknown-time earnings event risk" if risk_mode == "conservative" else "Earnings event risk"


def _event_risk_action(row: dict[str, Any], no_hold: bool, risk_mode: str) -> str:
    if not no_hold:
        return "Setup review only unless explicitly allowed"
    if row.get("report_time") == "premarket":
        return "Blocked - no-hold-through earnings rule"
    return "Analysis only - no-hold-through earnings rule active"


def _reason_from_missing(row: dict[str, Any], missing: list[str]) -> str:
    if row.get("setup_refresh_blocked"):
        return str(row.get("setup_unavailable_reason") or "quote/OHLCV sanity check failed")
    if row.get("ohlcv_freshness_status") != "fresh":
        return str(row.get("setup_unavailable_reason") or "OHLCV was unavailable or stale")
    if row.get("technical_refresh_status") not in {"succeeded", "partial"}:
        return "technical inputs were unavailable"
    if missing:
        return "setup plan missing required fields: " + ", ".join(missing)
    return "setup plan was not generated"


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number
