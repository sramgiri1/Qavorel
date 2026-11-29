"""Build the global Qavorel decision semantics contract."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .action_labels import trade_action_from_inputs
from .decision_types import AnalystTargetContext, QavorelDecisionSemantics
from .event_reaction import analyze_event_reaction, suppress_clean_news_label
from .execution_readiness import execution_readiness_label
from .precision_policy import build_precision_policy
from .reward_risk_framework import build_reward_risk_framework
from .stop_framework import build_stop_framework
from .timeframe_model import build_timeframe_views
from .volatility_risk import build_volatility_profile


def build_decision_semantics(
    payload: dict[str, Any],
    *,
    source_workflow: str,
    source_section: str = "",
    primary_timeframe: str = "swing",
    broker_requested: bool = False,
    config: dict[str, Any] | None = None,
) -> QavorelDecisionSemantics:
    candidate = _candidate_view(payload)
    resolution = payload.get("ticker_resolution", {}) if isinstance(payload.get("ticker_resolution"), dict) else {}
    ticker = str(candidate.get("ticker") or resolution.get("resolved_symbol") or payload.get("input") or "UNKNOWN").upper()
    company = str(candidate.get("company_name") or resolution.get("company_name") or "")
    trend_view = _trend_view(payload)
    stop_framework = build_stop_framework(candidate, config=config)
    reward_risk = build_reward_risk_framework(candidate, stop_framework)
    event_reaction = analyze_event_reaction(payload.get("news_catalyst", {}) if isinstance(payload.get("news_catalyst"), dict) else candidate, payload.get("quote", {}) if isinstance(payload.get("quote"), dict) else candidate, payload.get("_ohlcv_rows") or payload.get("ohlcv_rows") or [], payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {})
    volatility = build_volatility_profile(candidate, payload.get("_ohlcv_rows") or payload.get("ohlcv_rows") or [])
    precision = build_precision_policy(candidate, high_volatility=volatility.volatility_risk_label in {"High Volatility", "Extreme Volatility"})
    readiness = str(candidate.get("readiness_status") or candidate.get("readiness_badge") or candidate.get("plan_status_detail") or "Setup Not Available")
    trade_action = trade_action_from_inputs(readiness=readiness, stop_framework=stop_framework, reward_risk=reward_risk, event_reaction=event_reaction)
    execution = execution_readiness_label(source_workflow=source_workflow, trade_action=trade_action, stop_framework=stop_framework, event_reaction=event_reaction, broker_requested=broker_requested)
    timeframes = [item.to_dict() for item in build_timeframe_views(trend_view=trend_view, trade_action=trade_action, stop_framework=stop_framework, reward_risk=reward_risk, primary_timeframe=primary_timeframe)]
    analyst = _analyst_context(payload, candidate)
    warnings = []
    for item in [stop_framework, reward_risk, event_reaction, volatility, precision, analyst]:
        warnings.extend(getattr(item, "warnings", []) or [])
    asset_warnings = _asset_special_cases(payload, candidate)
    warnings.extend(asset_warnings)
    reason = _reason_summary(trend_view, trade_action, reward_risk, stop_framework, event_reaction)
    return QavorelDecisionSemantics(
        ticker=ticker,
        company_name=company,
        source_workflow=source_workflow,
        source_section=source_section,
        generated_at=str(payload.get("generated_at") or _now()),
        trend_view=trend_view,
        trade_action=trade_action,
        execution_readiness=execution,
        analysis_timeframes=timeframes,
        primary_timeframe=primary_timeframe,
        stop_framework=stop_framework.to_dict(),
        reward_risk_framework=reward_risk.to_dict(),
        event_reaction=event_reaction.to_dict(),
        news_reaction_state=suppress_clean_news_label(payload.get("news_catalyst", {}) if isinstance(payload.get("news_catalyst"), dict) else candidate, event_reaction),
        market_sentiment=payload.get("market_sentiment", {}) if isinstance(payload.get("market_sentiment"), dict) else {},
        sector_sentiment=payload.get("sector_sentiment", {}) if isinstance(payload.get("sector_sentiment"), dict) else {},
        volatility_profile=volatility.to_dict(),
        precision_policy=precision.to_dict(),
        analyst_target_context=analyst.to_dict(),
        asset_special_cases=asset_warnings,
        source_confidence=payload.get("source_confidence", {}) if isinstance(payload.get("source_confidence"), dict) else {},
        safety_status=payload.get("safety_status", {}) if isinstance(payload.get("safety_status"), dict) else {},
        reason_summary=reason,
        bullish_case=_bullish_case(trend_view, stop_framework, event_reaction),
        bearish_case=_bearish_case(stop_framework, reward_risk, event_reaction, volatility),
        what_would_change_view=[
            "A valid tactical stop forms near support/retest.",
            "Reward/risk improves after pullback or target expansion.",
            "Post-event reaction risk clears with supportive price/volume confirmation.",
            "Market or sector regime changes materially.",
        ],
        warnings=sorted(set(warnings)),
    )


def _candidate_view(payload: dict[str, Any]) -> dict[str, Any]:
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    quote = payload.get("quote", {}) if isinstance(payload.get("quote"), dict) else {}
    technical = payload.get("technical_indicators", {}) if isinstance(payload.get("technical_indicators"), dict) else {}
    fundamentals = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    row = {}
    row.update(payload if "ticker" in payload else {})
    row.update(setup)
    row.update(technical)
    row.update({k: v for k, v in quote.items() if k not in row or row.get(k) is None})
    row["current_price"] = row.get("current_price") or quote.get("current_price")
    row["ticker"] = row.get("ticker") or payload.get("input")
    row["company_name"] = row.get("company_name") or (payload.get("ticker_resolution", {}) or {}).get("company_name")
    row["beta"] = row.get("beta") or fundamentals.get("beta")
    return row


def _trend_view(payload: dict[str, Any]) -> str:
    verdict = payload.get("verdict", {}) if isinstance(payload.get("verdict"), dict) else {}
    grades = payload.get("qavorel_grades", {}) if isinstance(payload.get("qavorel_grades"), dict) else {}
    return str(verdict.get("trend_view") or verdict.get("overall_label") or grades.get("Overall Qavorel View") or "Unavailable")


def _analyst_context(payload: dict[str, Any], candidate: dict[str, Any]) -> AnalystTargetContext:
    fundamentals = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    low = _num(fundamentals.get("target_low_price") or fundamentals.get("analyst_target_low"))
    avg = _num(fundamentals.get("target_mean_price") or fundamentals.get("target_median_price") or fundamentals.get("analyst_target_average"))
    high = _num(fundamentals.get("target_high_price") or fundamentals.get("analyst_target_high"))
    target_1 = _num(candidate.get("target_1"))
    target_2 = _num(candidate.get("target_2"))
    warnings = [] if avg or high or low else ["Analyst target context unavailable."]
    return AnalystTargetContext(low, avg, high, fundamentals.get("provider") or "unavailable", _relation(target_1, avg, high), _relation(target_2, avg, high), "provider_latest" if avg or high or low else "unavailable", warnings)


def _relation(target: float | None, avg: float | None, high: float | None) -> str:
    if target is None or avg is None:
        return "unavailable"
    if high is not None and target > high * 1.03:
        return "above_high_end"
    if high is not None and target >= high * 0.95:
        return "near_high_end"
    if target > avg * 1.08:
        return "above_consensus"
    if target < avg * 0.92:
        return "below_consensus"
    return "near_consensus"


def _asset_special_cases(payload: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    asset_type = str((payload.get("ticker_resolution", {}) or {}).get("asset_type") or candidate.get("asset_type") or "common stock").lower()
    ticker = str(candidate.get("ticker") or payload.get("input") or "").upper()
    industry = str((payload.get("ticker_resolution", {}) or {}).get("industry") or candidate.get("industry") or "").lower()
    bars = _num((payload.get("ohlcv_summary", {}) or {}).get("bar_count"))
    if asset_type == "etf" or ticker in {"SPY", "QQQ", "IWM", "DIA"}:
        warnings.append("ETF-specific semantics: company earnings/news framework is not primary.")
    if any(token in ticker for token in {"UPRO", "TQQQ", "SQQQ", "SOXL", "SPXL"}):
        warnings.append("Leveraged/inverse ETF warning: daily reset and leverage decay can distort swing R/R.")
    if asset_type == "adr":
        warnings.append("ADR warning: foreign market, currency, and home-listing risk may affect reactions.")
    if "." in ticker or "-" in ticker:
        warnings.append("Class/share symbol ambiguity warning; verify exact tradable symbol.")
    if bars is not None and bars < 200:
        warnings.append("Limited OHLCV history; long-term trend confidence is lower.")
    if "biotech" in industry:
        warnings.append("Biotech/binary-event risk can override technical setup.")
    return warnings


def _reason_summary(trend: str, action: str, rr: Any, stops: Any, event: Any) -> str:
    if event.post_event_risk_label in {"elevated", "severe"}:
        return f"{trend} trend context, but event reaction risk is {event.post_event_risk_label}; action is {action}."
    if rr.displayed_rr_basis == "structural_invalidation":
        return f"{trend} trend context, but R/R is based on structural invalidation; tactical swing R/R is unavailable."
    if stops.primary_execution_stop_type == "unavailable":
        return f"{trend} trend context, but no valid tactical/swing stop is available."
    return f"{trend} trend context with trade action: {action}."


def _bullish_case(trend: str, stops: Any, event: Any) -> list[str]:
    out = [f"Trend view is {trend}."]
    if stops.tactical_stop.valid_for_execution:
        out.append("A tactical stop is available for swing review.")
    if event.catalyst_action in {"Clear", "Positive Catalyst"}:
        out.append("Event/news reaction does not currently block the research view.")
    return out


def _bearish_case(stops: Any, rr: Any, event: Any, vol: Any) -> list[str]:
    out = []
    if stops.primary_execution_stop_type == "unavailable":
        out.append("No execution-valid tactical/swing stop is available.")
    if rr.displayed_rr_basis == "structural_invalidation":
        out.append("Displayed R/R is structural research context, not tactical swing R/R.")
    if event.post_event_risk_label in {"elevated", "severe", "unavailable"}:
        out.append(f"Event reaction risk is {event.post_event_risk_label}.")
    if vol.volatility_risk_label in {"High Volatility", "Extreme Volatility"}:
        out.append("Volatility risk is elevated.")
    return out or ["Primary risk is failed setup confirmation or sector/market reversal."]


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
