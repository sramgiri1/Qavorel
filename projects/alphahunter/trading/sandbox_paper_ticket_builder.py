"""Build sandbox-only paper order tickets from active Qavorel setup cards."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError


READY_ACTIVE_STATUSES = {
    "Ready Now",
    "Entry Ready",
    "Entry Zone Active",
    "Support Entry Active",
    "Retest Entry Active",
    "Breakout Active",
    "Breakout Trigger Active",
}

BLOCKED_STATUS_PARTS = {
    "wait for pullback",
    "wait for deep pullback",
    "breakout trigger pending",
    "trigger pending",
    "watch-first",
    "watch first",
    "near breakout",
    "base forming",
    "research plan pending",
    "missing plan",
    "invalid plan",
    "stale critical",
    "data_blocked",
    "data blocked",
    "avoid",
    "target too stretched",
    "weak / impossible",
    "weak current r/r",
    "no clear entry",
    "analysis_only",
    "blocked_hold_through_event",
    "blocked_low_liquidity",
    "blocked_missing_quote",
    "blocked_wide_spread",
    "blocked_low_price",
    "blocked_invalid_plan",
    "blocked_stale_data",
}


@dataclass
class SandboxPaperTradeTicket:
    run_id: str
    ticker: str
    company_name: str
    source_section: str
    signal: str
    setup_type: str
    readiness_badge: str
    current_price: float
    entry_low: float
    entry_high: float
    target_1: float
    target_2: float
    invalidation: float
    reward_risk: float | None
    quantity: int
    order_action: str = "BUY"
    order_type: str = "LIMIT"
    limit_price: float = 0.0
    limit_price_source: str = "current_price_capped_at_entry_high"
    market_session: str = "REGULAR"
    order_term: str = "GOOD_FOR_DAY"
    account_id_key_source: str = "unresolved"
    environment: str = "sandbox"
    report_date: str | None = None
    report_time: str | None = None
    earnings_risk_mode: str | None = None
    no_hold_through_event_status: str | None = None
    final_action: str | None = None
    event_risk_warning: str | None = None
    latest_news_checked: bool = False
    catalyst_risk_label: str | None = None
    news_gate_status: str | None = None
    latest_news_headline: str | None = None
    news_gate_override_used: bool = False
    quote_provider: str | None = None
    quote_realtime_status: str | None = None
    quote_bid: float | None = None
    quote_ask: float | None = None
    quote_spread_bps: float | None = None
    quote_fetched_at: str | None = None
    final_quote_price: float | None = None
    final_bid: float | None = None
    final_ask: float | None = None
    final_spread_bps: float | None = None
    final_quote_provider: str | None = None
    final_quote_status: str | None = None
    final_quote_fetched_at: str | None = None
    quote_age_seconds: float | None = None
    readiness_before_refresh: str | None = None
    readiness_after_refresh: str | None = None
    readiness_changed: bool = False
    readiness_change_reason: str | None = None
    research_candidate: bool = True
    actionable_watch: bool = False
    entry_ready: bool = False
    sandbox_eligible: bool = True
    sandbox_order_created: bool = False
    confidence_bucket: str = "sandbox_eligible"
    plan_source: str = "saved"
    plan_repair_status: str | None = None
    plan_repair_reason: str | None = None
    quantity_mode: str = "fixed_shares"
    requested_quantity: int = 10
    quantity_source: str = "user_cli_flag"
    position_notional: float | None = None
    entry_vs_entry_low: float | None = None
    entry_vs_entry_high: float | None = None
    entry_zone_position_pct: float | None = None
    entry_distance_from_mid: float | None = None
    entry_distance_atr: float | None = None
    entry_price_quality: str = "Unknown"
    entry_timing_label: str = "Unknown"
    price_provider: str | None = None
    quote_freshness: str | None = None
    technical_data_source: str | None = None
    news_provider: str | None = None
    news_freshness: str | None = None
    source_pool: str | None = None
    selected_source_pool: str | None = None
    selected_reason: str | None = None
    why_tradeable_now: str | None = None
    market_regime_label: str | None = None
    market_sentiment_score: float | None = None
    market_action: str | None = None
    sector_name: str | None = None
    sector_etf: str | None = None
    sector_regime_label: str | None = None
    sector_sentiment_score: float | None = None
    sector_action: str | None = None
    sentiment_boost: float | None = None
    sentiment_penalty: float | None = None
    sentiment_gate_status: str | None = None
    sentiment_gate_reason: str | None = None
    sentiment_check_attempted: bool = False
    sentiment_evidence_required: bool = False
    sentiment_evidence_available: bool = False
    fresh_sentiment_data_available: bool = False
    fill_status: str = "previewed"
    fill_assumption: str = "Sandbox paper P/L is simulated. Positions use broker fill status when available."

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_sandbox_paper_ticket(
    candidate: dict[str, Any],
    *,
    run_id: str,
    source_section: str,
    quantity: int | None = None,
    account_id_key_source: str = "unresolved",
    account_equity: float | None = None,
    config: dict[str, Any] | None = None,
    daily_notional_used: float = 0.0,
    new_positions_today: int = 0,
    max_order_notional: float | None = None,
    remaining_batch_slots: int | None = None,
) -> SandboxPaperTradeTicket:
    """Return a sandbox paper LIMIT BUY ticket or raise with a safe blocker."""

    blockers = sandbox_ticket_blockers(candidate, source_section=source_section)
    if blockers:
        raise BrokerOrderError("; ".join(blockers))
    ticker = str(candidate.get("ticker") or "").upper().strip()
    current = _number(candidate.get("current_price"))
    entry_low, entry_high = _entry_zone(candidate)
    target_1 = _number(candidate.get("target_1"))
    target_2 = _number(candidate.get("target_2"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    if not ticker or current is None or entry_low is None or entry_high is None or target_1 is None or target_2 is None or invalidation is None:
        raise BrokerOrderError("Missing required plan levels for sandbox paper ticket.")
    from projects.alphahunter.trading.risk_position_sizing import sizing_from_config
    from projects.alphahunter.trading.sandbox_batch_risk import batch_limit_blockers, load_sandbox_risk_config, spread_order_notional_cap
    from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG

    risk_config = config or load_sandbox_risk_config() or DEFAULT_TRADE_CONFIG
    limits = risk_config.get("limits", risk_config)
    max_new = limits.get("sandbox_max_new_positions_per_day")
    if max_new in {None, ""}:
        max_new = 5
    if max_new not in {None, ""} and int(new_positions_today) >= int(max_new):
        raise BrokerOrderError("max_new_positions_per_day")
    limit_preview = current if "breakout" in _status(candidate).lower() else min(current, entry_high)
    spread_cap = max_order_notional
    if spread_cap in {None, ""} and remaining_batch_slots not in {None, ""}:
        spread_cap = spread_order_notional_cap(
            daily_notional_used=daily_notional_used,
            remaining_slots=int(remaining_batch_slots),
            config=risk_config,
        )
    sizing = sizing_from_config(
        {**candidate, "limit_price": limit_preview, "current_price": current, "invalidation": invalidation},
        risk_config,
        account_equity=account_equity or candidate.get("account_equity"),
        daily_notional_used=daily_notional_used,
        quantity_override=quantity,
        max_order_notional=spread_cap,
        allow_one_share_within_hard_caps=spread_cap not in {None, ""},
    )
    quantity = int(sizing["quantity"])
    if quantity <= 0:
        raise BrokerOrderError("Quantity must be positive.")
    limit_blockers = batch_limit_blockers(
        notional=round(int(quantity) * round(limit_preview, 2), 2),
        daily_notional_used=daily_notional_used,
        new_positions_today=new_positions_today,
        config=risk_config,
    )
    if limit_blockers:
        raise BrokerOrderError("; ".join(limit_blockers))
    readiness = _status(candidate)
    is_breakout = "breakout" in readiness.lower()
    if not is_breakout and current > entry_high + 0.001:
        raise BrokerOrderError("Current price is above the entry zone; sandbox paper order blocked.")
    limit_price = current if is_breakout else min(current, entry_high)
    entry_quality = entry_quality_metrics(
        current_price=current,
        entry_low=entry_low,
        entry_high=entry_high,
        atr=_number(candidate.get("atr") or candidate.get("atr_value")),
    )
    quote_provider = _optional_text(candidate.get("quote_provider"))
    quote_status = _optional_text(candidate.get("quote_realtime_status") or candidate.get("quote_freshness_status"))
    return SandboxPaperTradeTicket(
        run_id=run_id,
        ticker=ticker,
        company_name=str(candidate.get("company_name") or ""),
        source_section=source_section,
        signal=str(candidate.get("signal") or candidate.get("signal_display") or ""),
        setup_type=str(candidate.get("setup_type") or candidate.get("pre_breakout_stage") or ""),
        readiness_badge=readiness,
        current_price=round(current, 2),
        entry_low=round(entry_low, 2),
        entry_high=round(entry_high, 2),
        target_1=round(target_1, 2),
        target_2=round(target_2, 2),
        invalidation=round(invalidation, 2),
        reward_risk=_reward_risk(candidate),
        quantity=int(quantity),
        limit_price=round(limit_price, 2),
        limit_price_source="breakout_current_price" if is_breakout else "min_current_price_entry_high",
        account_id_key_source=account_id_key_source,
        report_date=_optional_text(candidate.get("report_date")),
        report_time=_optional_text(candidate.get("report_time")),
        earnings_risk_mode=_optional_text(candidate.get("earnings_risk_mode")),
        no_hold_through_event_status=_optional_text(candidate.get("hold_through_status") or candidate.get("no_hold_through_event_status")),
        final_action=_optional_text(candidate.get("final_action")),
        event_risk_warning=_optional_text(candidate.get("event_risk") or candidate.get("event_risk_warning")),
        latest_news_checked=bool(candidate.get("latest_news_checked")),
        catalyst_risk_label=_optional_text(candidate.get("catalyst_risk_label")),
        news_gate_status=_optional_text(candidate.get("news_gate_status")),
        latest_news_headline=_optional_text(candidate.get("latest_material_headline")),
        news_gate_override_used=bool(candidate.get("sandbox_news_gate_override_used")),
        quote_provider=quote_provider,
        quote_realtime_status=_optional_text(candidate.get("quote_realtime_status")),
        quote_bid=_number(candidate.get("quote_bid") or candidate.get("bid")),
        quote_ask=_number(candidate.get("quote_ask") or candidate.get("ask")),
        quote_spread_bps=_number(candidate.get("quote_spread_bps") or candidate.get("spread_bps")),
        quote_fetched_at=_optional_text(candidate.get("quote_fetched_at")),
        final_quote_price=_number(candidate.get("final_quote_price") or candidate.get("current_price")),
        final_bid=_number(candidate.get("final_bid") or candidate.get("quote_bid") or candidate.get("bid")),
        final_ask=_number(candidate.get("final_ask") or candidate.get("quote_ask") or candidate.get("ask")),
        final_spread_bps=_number(candidate.get("final_spread_bps") or candidate.get("quote_spread_bps") or candidate.get("spread_bps")),
        final_quote_provider=_optional_text(candidate.get("final_quote_provider") or candidate.get("quote_provider")),
        final_quote_status=_optional_text(candidate.get("final_quote_status") or candidate.get("quote_realtime_status") or candidate.get("quote_freshness_status")),
        final_quote_fetched_at=_optional_text(candidate.get("final_quote_fetched_at") or candidate.get("quote_fetched_at")),
        quote_age_seconds=_number(candidate.get("quote_age_seconds")),
        readiness_before_refresh=_optional_text(candidate.get("readiness_before_refresh")),
        readiness_after_refresh=_optional_text(candidate.get("readiness_after_refresh") or readiness),
        readiness_changed=bool(candidate.get("readiness_changed")),
        readiness_change_reason=_optional_text(candidate.get("readiness_change_reason")),
        research_candidate=True,
        actionable_watch=False,
        entry_ready=True,
        sandbox_eligible=True,
        sandbox_order_created=True,
        confidence_bucket=_optional_text(candidate.get("confidence_bucket")) or "sandbox_eligible",
        plan_source=_optional_text(candidate.get("plan_source")) or "saved",
        plan_repair_status=_optional_text(candidate.get("plan_repair_status")),
        plan_repair_reason=_optional_text(candidate.get("plan_repair_reason")),
        quantity_mode=str(sizing.get("quantity_mode") or "risk_per_trade"),
        requested_quantity=int(quantity),
        quantity_source=_optional_text(candidate.get("quantity_source")) or ("user_cli_flag" if sizing.get("quantity_override") else "risk_per_trade"),
        position_notional=round(int(quantity) * round(limit_price, 2), 2),
        entry_vs_entry_low=entry_quality["entry_vs_entry_low"],
        entry_vs_entry_high=entry_quality["entry_vs_entry_high"],
        entry_zone_position_pct=entry_quality["entry_zone_position_pct"],
        entry_distance_from_mid=entry_quality["entry_distance_from_mid"],
        entry_distance_atr=entry_quality["entry_distance_atr"],
        entry_price_quality=entry_quality["entry_price_quality"],
        entry_timing_label=entry_quality["entry_timing_label"],
        price_provider=quote_provider,
        quote_freshness=quote_status,
        technical_data_source=_optional_text(candidate.get("technical_data_source") or candidate.get("data_source")),
        news_provider=_optional_text(candidate.get("news_provider_used") or candidate.get("news_provider")),
        news_freshness=_optional_text(candidate.get("news_freshness_status") or candidate.get("news_gate_status")),
        market_regime_label=_optional_text(candidate.get("market_regime_label")),
        market_sentiment_score=_number(candidate.get("market_sentiment_score")),
        market_action=_optional_text(candidate.get("market_action")),
        sector_name=_optional_text(candidate.get("sector_name") or candidate.get("sector")),
        sector_etf=_optional_text(candidate.get("sector_etf")),
        sector_regime_label=_optional_text(candidate.get("sector_regime_label")),
        sector_sentiment_score=_number(candidate.get("sector_sentiment_score")),
        sector_action=_optional_text(candidate.get("sector_action")),
        sentiment_boost=_number(candidate.get("sentiment_boost")),
        sentiment_penalty=_number(candidate.get("sentiment_penalty")),
        sentiment_gate_status=_optional_text(candidate.get("sentiment_gate_status")),
        sentiment_gate_reason=_optional_text(candidate.get("sentiment_gate_reason")),
        sentiment_check_attempted=bool(candidate.get("sentiment_check_attempted")),
        sentiment_evidence_required=bool(candidate.get("sentiment_evidence_required")),
        sentiment_evidence_available=bool(candidate.get("sentiment_evidence_available")),
        fresh_sentiment_data_available=bool(candidate.get("fresh_sentiment_data_available")),
    )


def sandbox_ticket_blockers(candidate: dict[str, Any], *, source_section: str) -> list[str]:
    blockers: list[str] = []
    ticker = str(candidate.get("ticker") or "").upper().strip()
    status = _status(candidate)
    combined = " ".join(
        str(candidate.get(key) or "")
        for key in (
            "ticker",
            "signal",
            "readiness_badge",
            "ready_to_enter_status",
            "investment_ready_status",
            "actionability_status",
            "plan_status",
            "plan_status_detail",
            "completion_status",
            "final_action",
            "hold_through_status",
        )
    ).lower()
    if not ticker:
        blockers.append("missing_ticker")
    if str(candidate.get("signal") or "").upper() in {"DATA_BLOCKED", "AVOID"}:
        blockers.append("blocked_signal")
    if not _active_status(status, candidate):
        blockers.append("not_active_entry_status")
    for marker in BLOCKED_STATUS_PARTS:
        if marker in combined:
            blockers.append(marker.replace(" ", "_").replace("/", "_"))
            break
    if "invalid" in str(candidate.get("plan_geometry_status") or "").lower():
        blockers.append("invalid_plan_geometry")
    if _stale(candidate):
        blockers.append("stale_critical_data")
    from projects.alphahunter.trading.event_risk import event_risk_blockers
    from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG

    block_days = int((DEFAULT_TRADE_CONFIG.get("trade_quality_gate") or {}).get("block_event_risk_within_days", 3) or 0)
    blockers.extend(event_risk_blockers(candidate, block_days=block_days))
    for field, value in {
        "current_price": candidate.get("current_price"),
        "entry_zone": candidate.get("entry_zone") or candidate.get("ideal_entry_low"),
        "target_1": candidate.get("target_1"),
        "target_2": candidate.get("target_2"),
        "invalidation": candidate.get("invalidation_level") or candidate.get("invalidation"),
    }.items():
        if not _present(value):
            blockers.append(f"missing_{field}")
    if _number(candidate.get("current_price")) is None:
        blockers.append("missing_current_price")
    entry_low, entry_high = _entry_zone(candidate)
    current = _number(candidate.get("current_price"))
    target_2 = _number(candidate.get("target_2"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    if entry_low is not None and entry_high is not None and entry_low > entry_high:
        blockers.append("invalid_entry_zone")
    if current is not None and entry_low is not None and entry_high is not None:
        if "breakout" not in status.lower() and current < entry_low - 0.001:
            blockers.append("current_price_below_entry_zone")
    if current is not None and target_2 is not None and invalidation is not None:
        if target_2 <= current or invalidation >= current:
            blockers.append("invalid_reward_risk_geometry")
    rr = _reward_risk(candidate)
    if rr is not None and rr <= 0:
        blockers.append("weak_or_impossible_reward_risk")
    plan_repair_status = str(candidate.get("plan_repair_status") or "").lower()
    if plan_repair_status in {"repair_needed", "repair_failed"}:
        blockers.append(f"plan_{plan_repair_status}")
    entry_quality = entry_quality_metrics(
        current_price=current,
        entry_low=entry_low,
        entry_high=entry_high,
        atr=_number(candidate.get("atr") or candidate.get("atr_value")),
    )
    if entry_quality.get("entry_timing_label") in {"Chasing", "Outside zone"} and "breakout" not in status.lower():
        blockers.append("entry_timing_not_acceptable")
    allow_news_unavailable = bool(candidate.get("allow_sandbox_with_news_unavailable"))
    allow_severe_negative = bool(candidate.get("allow_sandbox_with_severe_negative_news"))
    gate_status = str(candidate.get("news_gate_status") or "").lower()
    if bool(candidate.get("latest_news_checked")) is not True:
        if not allow_news_unavailable:
            blockers.append("latest_news_not_checked")
    if not gate_status:
        if not allow_news_unavailable:
            blockers.append("missing_news_gate_status")
    elif gate_status == "blocked":
        if not allow_severe_negative:
            blockers.append("news_gate_blocked")
    elif gate_status in {"unavailable", "stale"} and not allow_news_unavailable:
        blockers.append(f"news_gate_{gate_status}")
    if int(_number(candidate.get("severe_negative_count")) or 0) > 0 and not allow_severe_negative:
        blockers.append("severe_negative_catalyst")
    if str(candidate.get("sentiment_gate_status") or "").lower() == "blocked":
        blockers.append("sentiment_gate_blocked")
    catalyst_action = str(candidate.get("catalyst_action") or "").lower()
    if catalyst_action and catalyst_action != "allow_sandbox":
        if not (allow_news_unavailable and gate_status in {"", "unavailable", "stale"}) and not (allow_severe_negative and gate_status == "blocked"):
            blockers.append("catalyst_action_not_allow_sandbox")
    if bool(candidate.get("quote_validation_required")):
        validation_status = str(candidate.get("quote_validation_status") or "").lower()
        realtime_status = str(candidate.get("quote_realtime_status") or "").lower()
        freshness = str(candidate.get("quote_freshness_status") or "").lower()
        if validation_status != "passed":
            blockers.append(f"quote_validation_{validation_status or 'missing'}")
        if freshness in {"stale", "unknown"}:
            blockers.append("stale_quote")
        age = _number(candidate.get("quote_age_seconds"))
        max_age = _number(candidate.get("max_quote_age_seconds")) or 30
        if age is None:
            blockers.append("quote_timestamp_missing")
        elif age > float(max_age):
            blockers.append("stale_quote")
        provider = str(candidate.get("quote_provider") or candidate.get("final_quote_provider") or "").lower()
        if provider == "yfinance" or realtime_status == "delayed":
            blockers.append("delayed_quote_not_allowed_for_order_pricing")
        if bool(candidate.get("require_realtime_quotes")) and realtime_status != "realtime":
            blockers.append(f"quote_not_realtime_{realtime_status or 'unknown'}")
        if str(candidate.get("quote_provider") or "").lower() == "etrade" and realtime_status == "sandbox_sample":
            blockers.append("sandbox_quote_not_allowed_for_live_selection")
    return _dedupe(blockers)


def entry_quality_metrics(
    *,
    current_price: float | None,
    entry_low: float | None,
    entry_high: float | None,
    atr: float | None = None,
) -> dict[str, Any]:
    if current_price is None or entry_low is None or entry_high is None or entry_high < entry_low:
        return {
            "entry_vs_entry_low": None,
            "entry_vs_entry_high": None,
            "entry_zone_position_pct": None,
            "entry_distance_from_mid": None,
            "entry_distance_atr": None,
            "entry_price_quality": "Unknown",
            "entry_timing_label": "Unknown",
        }
    width = max(entry_high - entry_low, 0.01)
    mid = (entry_low + entry_high) / 2.0
    zone_pct = ((current_price - entry_low) / width) * 100.0
    distance_mid = current_price - mid
    distance_atr = (distance_mid / atr) if atr and atr > 0 else None
    if current_price < entry_low:
        label = "Outside zone"
        quality = "Outside zone"
    elif current_price > entry_high:
        label = "Chasing"
        quality = "Late entry"
    elif zone_pct <= 35:
        label = "Ideal entry"
        quality = "Ideal entry"
    elif zone_pct <= 85:
        label = "Acceptable entry"
        quality = "Acceptable entry"
    else:
        label = "Late entry"
        quality = "Late entry"
    return {
        "entry_vs_entry_low": round(current_price - entry_low, 4),
        "entry_vs_entry_high": round(current_price - entry_high, 4),
        "entry_zone_position_pct": round(zone_pct, 2),
        "entry_distance_from_mid": round(distance_mid, 4),
        "entry_distance_atr": round(distance_atr, 2) if distance_atr is not None else None,
        "entry_price_quality": quality,
        "entry_timing_label": label,
    }


def _optional_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _active_status(status: str, candidate: dict[str, Any]) -> bool:
    if status in READY_ACTIVE_STATUSES:
        return True
    if bool(candidate.get("ready_to_enter")) and status not in {"Wait for Pullback", "Breakout Trigger Pending", "Watch-First"}:
        return True
    return False


def _status(candidate: dict[str, Any]) -> str:
    for key in ("readiness_badge", "investment_ready_status", "ready_to_enter_status", "actionability_status", "plan_status", "plan_status_detail"):
        value = str(candidate.get(key) or "").strip()
        if value:
            if value.startswith("Not Ready - "):
                value = value.replace("Not Ready - ", "", 1)
            if value == "Breakout Trigger Active":
                return "Breakout Active"
            return value
    return "Watch-First"


def _entry_zone(candidate: dict[str, Any]) -> tuple[float | None, float | None]:
    low = _number(candidate.get("ideal_entry_low") or candidate.get("entry_low"))
    high = _number(candidate.get("ideal_entry_high") or candidate.get("entry_high"))
    if low is not None and high is not None:
        return low, high
    text = str(candidate.get("entry_zone") or candidate.get("ideal_entry_zone") or "")
    values = [_number(match) for match in re.findall(r"\$?\d+(?:,\d{3})*(?:\.\d+)?", text)]
    values = [value for value in values if value is not None]
    if len(values) >= 2:
        return values[0], values[1]
    if len(values) == 1:
        return values[0], values[0]
    return low, high


def _reward_risk(candidate: dict[str, Any]) -> float | None:
    for key in ("current_price_rr_to_target_2", "rr_from_current_price_to_target_2", "reward_risk_from_current", "reward_risk"):
        value = _number(candidate.get(key))
        if value is not None:
            return round(value, 2)
    current = _number(candidate.get("current_price"))
    target = _number(candidate.get("target_2"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    if current is None or target is None or invalidation is None:
        return None
    risk = current - invalidation
    reward = target - current
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def _stale(candidate: dict[str, Any]) -> bool:
    if bool(candidate.get("stale_critical_data") or candidate.get("stale_report") or candidate.get("report_stale")):
        return True
    if candidate.get("actionable") is False or str(candidate.get("actionability") or "").lower() in {"non_actionable", "stale"}:
        return True
    text = " ".join(str(candidate.get(key) or "") for key in ("price_freshness", "data_freshness", "freshness_status")).lower()
    return "stale critical" in text or "critical stale" in text


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        text = value.strip().lower()
        return bool(text) and text not in {"n/a", "na", "none", "unknown", "unavailable"}
    return True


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


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out
