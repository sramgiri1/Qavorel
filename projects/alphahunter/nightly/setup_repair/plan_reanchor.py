"""Re-anchor saved setup plans after a final quote refresh."""

from __future__ import annotations

import re
from typing import Any

from .plan_repair_types import PlanRepairResult


DEFAULT_REPAIR_CONFIG = {
    "enabled": True,
    "price_drift_repair_threshold_pct": 1.0,
    "block_if_repair_fails": True,
}


def reanchor_plan_for_quote(candidate: dict[str, Any], *, config: dict[str, Any] | None = None) -> PlanRepairResult:
    """Repair a candidate plan when the refreshed price moved away from the saved anchor.

    The repair is intentionally mechanical and conservative. It requires an existing usable
    entry zone and a current/final quote. If those are missing, the candidate is marked as
    repair-needed rather than inventing a plan from nothing.
    """

    cfg = {**DEFAULT_REPAIR_CONFIG, **(config or {})}
    ticker = str(candidate.get("ticker") or "").upper().strip()
    if not cfg.get("enabled", True):
        return PlanRepairResult(ticker=ticker, status="skipped", plan_source=str(candidate.get("plan_source") or "saved"), reason="plan_repair_disabled")

    final_price = _number(candidate.get("final_quote_price") or candidate.get("current_price"))
    previous_price = _number(
        candidate.get("previous_digest_current_price")
        or candidate.get("plan_anchor_price")
        or candidate.get("saved_plan_price")
        or candidate.get("original_current_price")
    )
    entry_low, entry_high = _entry_zone(candidate)
    target_1 = _number(candidate.get("target_1"))
    target_2 = _number(candidate.get("target_2"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    missing = [
        name
        for name, value in {
            "final_quote_price": final_price,
            "entry_zone": entry_low if entry_low is not None and entry_high is not None else None,
            "target_1": target_1,
            "target_2": target_2,
            "invalidation": invalidation,
        }.items()
        if value is None
    ]
    if missing:
        return PlanRepairResult(
            ticker=ticker,
            status="repair_needed",
            plan_source=str(candidate.get("plan_source") or "saved"),
            reason="missing_required_plan_fields",
            missing_fields=missing,
        )

    drift_pct = None
    if previous_price and previous_price > 0 and final_price is not None:
        drift_pct = round(abs(final_price - previous_price) / previous_price * 100.0, 2)
    threshold = float(cfg.get("price_drift_repair_threshold_pct") or 1.0)
    geometry_valid = _geometry_valid(final_price, entry_low, entry_high, target_2, invalidation)
    if geometry_valid and (drift_pct is None or drift_pct < threshold):
        return PlanRepairResult(
            ticker=ticker,
            status="not_needed",
            plan_source=str(candidate.get("plan_source") or "saved"),
            price_drift_pct=drift_pct,
            reason="price_drift_within_threshold",
        )

    if final_price is None or entry_low is None or entry_high is None:
        return PlanRepairResult(
            ticker=ticker,
            status="repair_needed",
            plan_source=str(candidate.get("plan_source") or "saved"),
            price_drift_pct=drift_pct,
            reason="missing_price_or_entry_zone",
        )

    width = max(abs(entry_high - entry_low), final_price * 0.01)
    half_width = width / 2.0
    repaired_entry_low = round(max(0.01, final_price - half_width), 2)
    repaired_entry_high = round(final_price + half_width, 2)
    risk = max(final_price * 0.02, abs(final_price - float(invalidation or 0)) if invalidation and invalidation < final_price else width)
    repaired_invalidation = round(max(0.01, final_price - risk), 2)
    repaired_target_1 = round(final_price + 1.5 * risk, 2)
    repaired_target_2 = round(final_price + 2.25 * risk, 2)
    repaired_rr = round((repaired_target_2 - final_price) / max(final_price - repaired_invalidation, 0.01), 2)
    repaired = {
        "ideal_entry_low": repaired_entry_low,
        "ideal_entry_high": repaired_entry_high,
        "entry_low": repaired_entry_low,
        "entry_high": repaired_entry_high,
        "entry_zone": f"${repaired_entry_low:.2f} - ${repaired_entry_high:.2f}",
        "target_1": repaired_target_1,
        "target_2": repaired_target_2,
        "invalidation": repaired_invalidation,
        "invalidation_level": repaired_invalidation,
        "reward_risk": repaired_rr,
        "rr_from_current_price_to_target_2": repaired_rr,
        "current_price_rr_to_target_2": repaired_rr,
        "plan_source": "repaired_after_quote_refresh",
        "plan_repair_status": "repaired",
        "plan_repair_reason": "price_drift_exceeded_threshold" if drift_pct is not None and drift_pct >= threshold else "invalid_geometry_after_quote_refresh",
    }
    if not _geometry_valid(final_price, repaired_entry_low, repaired_entry_high, repaired_target_2, repaired_invalidation):
        return PlanRepairResult(
            ticker=ticker,
            status="repair_failed",
            plan_source=str(candidate.get("plan_source") or "saved"),
            price_drift_pct=drift_pct,
            reason="repaired_geometry_invalid",
            errors=["repair_geometry_invalid"],
        )

    candidate.update(repaired)
    return PlanRepairResult(
        ticker=ticker,
        status="repaired",
        plan_source="repaired_after_quote_refresh",
        price_drift_pct=drift_pct,
        reason=repaired["plan_repair_reason"],
        repaired_fields=repaired,
        warnings=["Plan levels were re-anchored from refreshed quote; use as sandbox paper validation, not broker advice."],
    )


def _geometry_valid(current: float | None, entry_low: float | None, entry_high: float | None, target_2: float | None, invalidation: float | None) -> bool:
    if current is None or entry_low is None or entry_high is None or target_2 is None or invalidation is None:
        return False
    if entry_low > entry_high:
        return False
    return target_2 > current and invalidation < current


def _entry_zone(candidate: dict[str, Any]) -> tuple[float | None, float | None]:
    low = _number(candidate.get("ideal_entry_low") or candidate.get("entry_low"))
    high = _number(candidate.get("ideal_entry_high") or candidate.get("entry_high"))
    if low is not None and high is not None:
        return low, high
    values = [_number(match) for match in re.findall(r"\$?\d+(?:,\d{3})*(?:\.\d+)?", str(candidate.get("entry_zone") or candidate.get("ideal_entry_zone") or ""))]
    values = [value for value in values if value is not None]
    if len(values) >= 2:
        return values[0], values[1]
    if len(values) == 1:
        return values[0], values[0]
    return low, high


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("$", "").replace(",", "").replace("R", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        return float(match.group(0)) if match else None
