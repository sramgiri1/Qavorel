"""High-quality trade eligibility gates."""

from __future__ import annotations

import re
from typing import Any

from .event_risk import event_risk_blockers
from .market_calendar import trading_date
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
    current_positions: list[dict[str, Any]] | None = None,
    account_equity: float | None = None,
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
    source = dict(item.source_record or {})
    source.setdefault("event_risk_label", item.event_risk_label)
    source.setdefault("earnings_date", item.earnings_date)
    block_days = int(gate.get("block_event_risk_within_days", 3) or 0)
    for code in event_risk_blockers(source, block_days=block_days, today=trading_date()):
        failed.append(code)
    limits = cfg.get("limits", {})
    positions = current_positions or []
    equity = float(account_equity or 0) or sum(float(row.get("market_value") or 0) for row in positions)
    if positions and equity > 0:
        symbol_value = sum(float(row.get("market_value") or 0) for row in positions if str(row.get("ticker") or "").upper() == item.ticker)
        sector_value = sum(float(row.get("market_value") or 0) for row in positions if item.sector and str(row.get("sector") or "") == item.sector)
        max_symbol_pct = float(limits.get("max_symbol_concentration_pct", 0.20) or 0.20)
        max_sector_pct = float(limits.get("max_sector_concentration_pct", 0.40) or 0.40)
        if symbol_value / equity >= max_symbol_pct:
            failed.append("max_symbol_concentration")
        if item.sector and sector_value / equity >= max_sector_pct:
            failed.append("max_sector_concentration")
        max_symbol_notional = float(limits.get("max_symbol_position_notional", 1000) or 1000)
        if symbol_value >= max_symbol_notional:
            failed.append("max_symbol_position_notional")
    return TradeEligibilityResult(eligible=not failed, passed=passed, failed=failed, warnings=warnings, candidate=item.to_dict())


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
