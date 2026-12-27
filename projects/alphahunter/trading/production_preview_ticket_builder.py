"""Production preview-only ticket builder."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError
from projects.alphahunter.trading.sandbox_paper_ticket_builder import entry_quality_metrics


ACTIVE_READINESS = {
    "Ready Now",
    "Entry Ready",
    "Entry Zone Active",
    "Support Entry Active",
    "Retest Entry Active",
    "Breakout Active",
}


@dataclass
class ProductionPreviewTicket:
    run_id: str
    ticker: str
    company_name: str
    source_section: str
    signal: str
    setup_type: str
    readiness_badge: str
    confidence_bucket: str
    current_price: float
    bid: float | None
    ask: float | None
    spread_bps: float | None
    quote_provider: str
    quote_status: str
    entry_low: float
    entry_high: float
    target_1: float
    target_2: float
    invalidation: float
    reward_risk: float | None
    quantity: int
    order_action: str
    order_type: str
    limit_price: float
    limit_price_source: str
    market_session: str
    order_term: str
    news_gate_status: str
    catalyst_risk_label: str
    account_id_key_source: str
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
    environment: str = "production_preview_only"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_production_preview_ticket(
    candidate: dict[str, Any],
    *,
    run_id: str,
    source_section: str,
    quantity: int = 1,
    account_id_key_source: str = "unresolved",
    allow_news_unavailable: bool = False,
) -> ProductionPreviewTicket:
    blockers = production_preview_blockers(candidate, quantity=quantity, allow_news_unavailable=allow_news_unavailable)
    if blockers:
        raise BrokerOrderError("; ".join(blockers))
    ticker = str(candidate.get("ticker") or "").upper().strip()
    current = _number(candidate.get("final_quote_price") or candidate.get("current_price"))
    low, high = _entry_zone(candidate)
    target_1 = _number(candidate.get("target_1"))
    target_2 = _number(candidate.get("target_2"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    if current is None or low is None or high is None or target_1 is None or target_2 is None or invalidation is None:
        raise BrokerOrderError("Missing required production preview plan levels.")
    readiness = _readiness(candidate)
    is_breakout = "breakout" in readiness.lower()
    limit_price = current if is_breakout else min(current, high)
    entry_quality = entry_quality_metrics(
        current_price=current,
        entry_low=low,
        entry_high=high,
        atr=_number(candidate.get("atr") or candidate.get("atr_value")),
    )
    if entry_quality.get("entry_timing_label") in {"Chasing", "Outside zone"} and not is_breakout:
        raise BrokerOrderError("Production preview blocked because entry timing is not acceptable.")
    return ProductionPreviewTicket(
        run_id=run_id,
        ticker=ticker,
        company_name=str(candidate.get("company_name") or ""),
        source_section=source_section,
        signal=str(candidate.get("signal") or candidate.get("signal_display") or ""),
        setup_type=str(candidate.get("setup_type") or candidate.get("pre_breakout_stage") or ""),
        readiness_badge=readiness,
        confidence_bucket=str(candidate.get("confidence_bucket") or "sandbox_eligible"),
        current_price=round(current, 2),
        bid=_number(candidate.get("final_bid") or candidate.get("quote_bid") or candidate.get("bid")),
        ask=_number(candidate.get("final_ask") or candidate.get("quote_ask") or candidate.get("ask")),
        spread_bps=_number(candidate.get("final_spread_bps") or candidate.get("quote_spread_bps") or candidate.get("spread_bps")),
        quote_provider=str(candidate.get("final_quote_provider") or candidate.get("quote_provider") or "unknown"),
        quote_status=str(candidate.get("final_quote_status") or candidate.get("quote_realtime_status") or candidate.get("quote_freshness_status") or "unknown"),
        entry_low=round(low, 2),
        entry_high=round(high, 2),
        target_1=round(target_1, 2),
        target_2=round(target_2, 2),
        invalidation=round(invalidation, 2),
        reward_risk=_reward_risk(candidate),
        quantity=int(quantity),
        order_action="BUY",
        order_type="LIMIT",
        limit_price=round(limit_price, 2),
        limit_price_source="breakout_current_price" if is_breakout else "min_current_price_entry_high",
        market_session="REGULAR",
        order_term="GOOD_FOR_DAY",
        news_gate_status=str(candidate.get("news_gate_status") or "unavailable"),
        catalyst_risk_label=str(candidate.get("catalyst_risk_label") or "News Unavailable"),
        account_id_key_source=account_id_key_source,
        market_regime_label=_optional(candidate.get("market_regime_label")),
        market_sentiment_score=_number(candidate.get("market_sentiment_score")),
        market_action=_optional(candidate.get("market_action")),
        sector_name=_optional(candidate.get("sector_name") or candidate.get("sector")),
        sector_etf=_optional(candidate.get("sector_etf")),
        sector_regime_label=_optional(candidate.get("sector_regime_label")),
        sector_sentiment_score=_number(candidate.get("sector_sentiment_score")),
        sector_action=_optional(candidate.get("sector_action")),
        sentiment_boost=_number(candidate.get("sentiment_boost")),
        sentiment_penalty=_number(candidate.get("sentiment_penalty")),
        sentiment_gate_status=_optional(candidate.get("sentiment_gate_status")),
        sentiment_gate_reason=_optional(candidate.get("sentiment_gate_reason")),
        sentiment_check_attempted=bool(candidate.get("sentiment_check_attempted")),
        sentiment_evidence_required=bool(candidate.get("sentiment_evidence_required")),
        sentiment_evidence_available=bool(candidate.get("sentiment_evidence_available")),
        fresh_sentiment_data_available=bool(candidate.get("fresh_sentiment_data_available")),
    )


def production_preview_blockers(candidate: dict[str, Any], *, quantity: int, allow_news_unavailable: bool = False) -> list[str]:
    blockers: list[str] = []
    ticker = str(candidate.get("ticker") or "").upper().strip()
    readiness = _readiness(candidate)
    current = _number(candidate.get("final_quote_price") or candidate.get("current_price"))
    low, high = _entry_zone(candidate)
    if not ticker:
        blockers.append("missing_ticker")
    if quantity != 1:
        blockers.append("production_preview_quantity_must_be_1")
    if str(candidate.get("signal") or "").upper() in {"DATA_BLOCKED", "AVOID"}:
        blockers.append("blocked_signal")
    if readiness not in ACTIVE_READINESS:
        blockers.append("not_active_entry_status")
    if current is None:
        blockers.append("missing_final_quote")
    quote_status = str(candidate.get("quote_validation_status") or "passed").lower()
    if quote_status not in {"passed", ""}:
        blockers.append(f"quote_validation_{quote_status}")
    freshness = str(candidate.get("quote_freshness_status") or candidate.get("final_quote_status") or "").lower()
    if freshness == "stale":
        blockers.append("stale_quote")
    if low is None or high is None or low > high:
        blockers.append("missing_or_invalid_entry_zone")
    elif current is not None and "breakout" not in readiness.lower():
        if current < low - 0.001:
            blockers.append("current_price_below_entry_zone")
        if current > high + 0.001:
            blockers.append("current_price_above_entry_zone")
    for field, value in {
        "target_1": candidate.get("target_1"),
        "target_2": candidate.get("target_2"),
        "invalidation": candidate.get("invalidation_level") or candidate.get("invalidation"),
    }.items():
        if not _present(value):
            blockers.append(f"missing_{field}")
    if str(candidate.get("plan_repair_status") or "").lower() in {"repair_needed", "repair_failed"}:
        blockers.append("plan_repair_needed")
    if bool(candidate.get("latest_news_checked")) is not True and not allow_news_unavailable:
        blockers.append("latest_news_not_checked")
    gate = str(candidate.get("news_gate_status") or "").lower()
    allowed_gates = {"passed", "warning"}
    if allow_news_unavailable:
        allowed_gates.update({"unavailable", "stale", ""})
    if gate not in allowed_gates:
        blockers.append(f"news_gate_{gate or 'missing'}")
    if int(_number(candidate.get("severe_negative_count")) or 0) > 0:
        blockers.append("severe_negative_catalyst")
    if str(candidate.get("sentiment_gate_status") or "").lower() == "blocked":
        blockers.append("sentiment_gate_blocked")
    from projects.alphahunter.trading.event_risk import event_risk_blockers
    from projects.alphahunter.trading.stale_report_gate import is_stale_report
    from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG

    if is_stale_report(candidate):
        blockers.append("stale_report_non_actionable")
    block_days = int((DEFAULT_TRADE_CONFIG.get("trade_quality_gate") or {}).get("block_event_risk_within_days", 3) or 0)
    blockers.extend(event_risk_blockers(candidate, block_days=block_days))
    if str(candidate.get("catalyst_action") or "allow_sandbox").lower() not in {"allow_sandbox", ""}:
        blockers.append("catalyst_action_not_allow_preview")
    rr = _reward_risk(candidate)
    if rr is not None and rr <= 0:
        blockers.append("weak_or_impossible_reward_risk")
    return _dedupe(blockers)


def _readiness(candidate: dict[str, Any]) -> str:
    for key in ("readiness_after_refresh", "readiness_badge", "ready_to_enter_status", "actionability_status", "plan_status"):
        value = str(candidate.get(key) or "").strip()
        if value:
            return "Entry Zone Active" if value == "Ready Now" else value
    return ""


def _entry_zone(candidate: dict[str, Any]) -> tuple[float | None, float | None]:
    zone = candidate.get("entry_zone")
    if isinstance(zone, dict):
        return _number(zone.get("low")), _number(zone.get("high"))
    if isinstance(zone, (list, tuple)) and len(zone) >= 2:
        return _number(zone[0]), _number(zone[1])
    return _number(candidate.get("entry_low") or candidate.get("ideal_entry_low")), _number(candidate.get("entry_high") or candidate.get("ideal_entry_high"))


def _reward_risk(candidate: dict[str, Any]) -> float | None:
    for key in ("reward_risk", "reward_risk_ratio", "rr"):
        value = _number(candidate.get(key))
        if value is not None:
            return round(value, 2)
    current = _number(candidate.get("final_quote_price") or candidate.get("current_price"))
    target = _number(candidate.get("target_2") or candidate.get("target_1"))
    invalidation = _number(candidate.get("invalidation_level") or candidate.get("invalidation"))
    if current is None or target is None or invalidation is None or current <= invalidation:
        return None
    return round((target - current) / (current - invalidation), 2)


def _number(value: Any) -> float | None:
    if value in {None, ""}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _optional(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _present(value: Any) -> bool:
    if value in {None, ""}:
        return False
    if isinstance(value, (list, tuple, dict)):
        return bool(value)
    return _number(value) is not None or bool(str(value).strip())


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)
    return output
