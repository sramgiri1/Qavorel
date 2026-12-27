"""High-quality trade eligibility gates."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from .trade_config import DEFAULT_TRADE_CONFIG
from .trade_types import TradeCandidate, TradeEligibilityResult


def candidate_from_top_pick(record: dict[str, Any]) -> TradeCandidate:
    rr_current = record.get("rr_from_current_price_to_target_2")
    if rr_current is None:
        matrix = record.get("reward_risk_matrix") if isinstance(record.get("reward_risk_matrix"), dict) else {}
        rr_current = matrix.get("rr_from_current_price_to_target_2")
    return TradeCandidate(
        ticker=str(record.get("ticker") or "").upper(),
        company_name=str(record.get("company_name") or ""),
        sector=str(record.get("sector") or ""),
        signal=str(record.get("signal") or record.get("signal_display") or ""),
        source_universe=str(record.get("source_universe") or "sp500_top_picks"),
        complete_research_setup=bool(record.get("complete_research_setup", record.get("completion_status") == "complete")),
        plan_geometry_status=str(record.get("plan_geometry_status") or record.get("validation_status") or ""),
        setup_quality_score=_float(record.get("setup_quality_score") or record.get("research_plan_quality_score")),
        atr_check_label=str(record.get("atr_check_label") or record.get("atr_check") or ""),
        volume_confirmation_label=str(record.get("volume_confirmation_label") or record.get("volume_confirmation") or record.get("volume") or ""),
        relative_strength_label=str(record.get("relative_strength_label") or record.get("relative_strength") or ""),
        reward_risk_from_current=_float(rr_current or record.get("reward_risk_from_current")),
        current_price=_float(record.get("current_price")),
        ideal_entry_low=_float(record.get("ideal_entry_low")) or _entry_zone_bounds(record.get("entry_zone"))[0],
        ideal_entry_high=_float(record.get("ideal_entry_high")) or _entry_zone_bounds(record.get("entry_zone"))[1],
        invalidation_level=_float(record.get("invalidation_level") or record.get("invalidation")),
        event_risk_label=str(record.get("event_risk_label") or record.get("event_risk") or ""),
        earnings_date=str(record.get("earnings_date") or record.get("next_earnings_date") or record.get("report_date") or "") or None,
        stale_critical_data=bool(record.get("stale_critical_data") or record.get("critical_price_stale")),
        source_record=record,
    )


def evaluate_trade_candidate(
    candidate: TradeCandidate | dict[str, Any],
    config: dict[str, Any] | None = None,
    *,
    existing_positions: list[str] | None = None,
    open_orders: list[str] | None = None,
    buying_power: float | None = None,
) -> TradeEligibilityResult:
    cfg = config or DEFAULT_TRADE_CONFIG
    gate = cfg.get("trade_quality_gate", {})
    item = candidate_from_top_pick(candidate) if isinstance(candidate, dict) else candidate
    passed: list[str] = []
    failed: list[str] = []
    warnings: list[str] = []

    def check(condition: bool, code: str) -> None:
        (passed if condition else failed).append(code)

    check(item.source_universe == gate.get("allowed_universe", "sp500_top_picks"), "allowed_universe_top_picks")
    check(item.complete_research_setup, "complete_research_plan")
    check(item.plan_geometry_status in {"valid", "valid_with_warnings"}, "valid_plan_geometry")
    min_quality = float(gate.get("minimum_setup_quality_score", 80))
    signal = item.signal.upper().replace(" ", "_")
    allowed_signals = {str(value).upper() for value in gate.get("allowed_signals", ["STRONG_BUY", "BUY"])}
    signal_ok = signal in allowed_signals
    if signal in {"WATCH", "WATCHLIST"} and gate.get("allow_watch_only_if_exceptional", False):
        signal_ok = (item.setup_quality_score or 0) >= float(gate.get("watch_exceptional_min_setup_quality", 90))
    check(signal_ok, "allowed_signal_or_exceptional_watch")
    check((item.setup_quality_score or 0) >= min_quality, "minimum_setup_quality_score")
    check(item.atr_check_label == "Realistic" if gate.get("require_atr_realistic", True) else bool(item.atr_check_label), "atr_realistic")
    check(item.volume_confirmation_label in set(gate.get("allowed_volume_confirmation", ["Positive", "Strong"])), "volume_confirmation_positive")
    allowed_rs = set(gate.get("allowed_relative_strength", ["Outperforming", "Leader"]))
    rs_label = item.relative_strength_label.lower()
    rs_ok = any(rs_label.startswith(str(value).lower()) for value in allowed_rs) or (
        gate.get("allow_relative_strength_unavailable", False) and "unavailable" in rs_label
    )
    check(rs_ok, "relative_strength_allowed")
    check((item.reward_risk_from_current or 0) >= float(gate.get("minimum_reward_risk_from_current", 1.5)), "minimum_reward_risk_from_current")
    check(not item.stale_critical_data if gate.get("require_fresh_price", True) else True, "fresh_price_required")
    check(signal not in {"DATA_BLOCKED", "AVOID"}, "exclude_data_blocked_or_avoid")
    check(item.ticker not in {symbol.upper() for symbol in existing_positions or []}, "no_duplicate_position")
    check(item.ticker not in {symbol.upper() for symbol in open_orders or []}, "no_duplicate_open_order")
    if buying_power is not None and item.current_price is not None:
        check(buying_power >= item.current_price, "buying_power_sufficient_for_minimum_ticket")
    if "earnings within" in item.event_risk_label.lower():
        failed.append("blocked_event_risk")
    block_days = int(gate.get("block_event_risk_within_days", 3) or 0)
    days_until = _days_until(item.earnings_date)
    if block_days > 0 and days_until is not None and 0 <= days_until <= block_days:
        failed.append("blocked_event_risk_within_days")
    return TradeEligibilityResult(eligible=not failed, passed=passed, failed=failed, warnings=warnings, candidate=item.to_dict())


def _days_until(value: str | None) -> int | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        target = date.fromisoformat(text)
    except ValueError:
        try:
            target = datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return (target - date.today()).days


def _float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _entry_zone_bounds(value: Any) -> tuple[float | None, float | None]:
    if value is None:
        return None, None
    numbers = [float(item) for item in re.findall(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))]
    if len(numbers) >= 2:
        return numbers[0], numbers[1]
    return None, None
