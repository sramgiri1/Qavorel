"""Shared Qavorel email cards."""

from __future__ import annotations

import html
from typing import Any

from .email_labels import human_label


def earnings_candidate_card(item: dict[str, Any], *, index: int) -> str:
    fields = [
        ("Report", f"{item.get('report_date') or ''} {item.get('report_time') or ''}".strip()),
        ("Price", _money(item.get("current_price"))),
        ("Setup type", item.get("setup_type") or "Earnings Calendar Setup"),
        ("Setup status", human_label(item.get("setup_plan_status") or item.get("setup_engine_status") or item.get("plan_status"))),
        ("Trend View", item.get("trend_view") or _sem(item, "trend_view")),
        ("Trade Action", item.get("trade_action") or _sem(item, "trade_action")),
        ("Execution Readiness", item.get("execution_readiness") or _sem(item, "execution_readiness")),
        ("Setup Score Source", human_label(item.get("setup_score_source") or "not evaluated")),
        ("Readiness", human_label(item.get("readiness_badge") or item.get("plan_status_detail"))),
        ("Liquidity", human_label(item.get("liquidity_status") or item.get("quote_status"))),
        ("Event risk", human_label(item.get("final_action") or item.get("earnings_risk_mode"))),
        ("Entry zone", item.get("entry_zone") or _zone(item.get("entry_low"), item.get("entry_high"))),
        ("Target 1", _money(item.get("target_1"))),
        ("Target 2", _money(item.get("target_2"))),
        ("Stop Type", _rr_basis(item)),
        ("Tactical Stop", _stop_level(item, "tactical_stop")),
        ("Structural Invalidation", _stop_level(item, "structural_invalidation") or _money(item.get("invalidation") or item.get("invalidation_level"))),
        ("Reward/Risk", _rr_display(item)),
        ("R/R from current", item.get("rr_from_current_price_to_target_2") or "Unavailable"),
        ("Time horizon", item.get("time_horizon") or "Unavailable"),
        ("ATR check", human_label(item.get("atr_check") or item.get("atr_check_label"))),
        ("Volume confirmation", human_label(item.get("volume_confirmation") or item.get("volume_confirmation_label"))),
        ("Relative strength", human_label(item.get("relative_strength") or item.get("relative_strength_label"))),
        ("Activation trigger", item.get("activation_trigger") or "Review after event and quote refresh."),
        ("Event / News Reaction", item.get("news_reaction_state") or _sem(item, "news_reaction_state") or f"{human_label(item.get('catalyst_risk_label') or 'news_unavailable')} / {human_label(item.get('news_gate_status') or 'unavailable')}"),
        ("Market", human_label(item.get("market_regime_label") or "unknown")),
        ("Sector", human_label(item.get("sector_regime_label") or "unknown")),
        ("Sentiment impact", _sentiment_impact(item)),
        ("Quote source", f"{item.get('quote_provider') or item.get('final_quote_provider') or 'Unavailable'} / {human_label(item.get('quote_freshness_status') or item.get('quote_status') or 'unavailable')}"),
        ("OHLCV source", f"{item.get('ohlcv_provider') or 'Unavailable'} / {human_label(item.get('ohlcv_freshness_status') or 'unavailable')}"),
        ("Plan source", human_label(item.get("setup_plan_source") or item.get("plan_source") or item.get("setup_score_source") or "unavailable")),
        ("Event-risk action", item.get("event_risk_action") or human_label(item.get("final_action") or "analysis_only")),
        ("Blocking headline", _blocking_headline(item)),
        ("Final action", human_label(item.get("final_action") or "analysis_only")),
        ("Next check", item.get("next_check") or "Review after earnings timing and fresh quote."),
    ]
    return _card(f"{index}. {item.get('ticker') or ''} {item.get('company_name') or ''}", fields)


def earnings_compact_card(item: dict[str, Any], *, index: int) -> str:
    fields = [
        ("Report", f"{item.get('report_date') or ''} {item.get('report_time') or ''}".strip()),
        ("Reason", human_label(item.get("bucket") or item.get("final_action") or "analysis_only")),
        ("Setup reason", item.get("setup_unavailable_reason") or item.get("setup_engine_fallback_reason") or human_label(item.get("setup_plan_status") or "not evaluated")),
        ("Action", human_label(item.get("user_facing_action") or item.get("final_action") or "analysis_only")),
        ("Trend View", item.get("trend_view") or _sem(item, "trend_view")),
        ("Trade Action", item.get("trade_action") or _sem(item, "trade_action")),
        ("Execution Readiness", item.get("execution_readiness") or _sem(item, "execution_readiness")),
        ("News gate", f"{human_label(item.get('catalyst_risk_label') or item.get('news_check_status') or 'news_unavailable')} / {human_label(item.get('news_gate_status') or 'unavailable')}"),
        ("Market", human_label(item.get("market_regime_label") or "unknown")),
        ("Sector", human_label(item.get("sector_regime_label") or "unknown")),
        ("Sentiment impact", _sentiment_impact(item)),
        ("Setup", human_label(item.get("setup_plan_status") or "not evaluated")),
        ("Quote", f"{item.get('quote_provider') or item.get('final_quote_provider') or 'Unavailable'} / {human_label(item.get('quote_freshness_status') or item.get('quote_status') or 'unavailable')}"),
        ("OHLCV", f"{item.get('ohlcv_provider') or 'Unavailable'} / {human_label(item.get('ohlcv_freshness_status') or 'unavailable')}"),
        ("Technical", human_label(item.get("technical_refresh_status") or item.get("technical_freshness_status") or "unavailable")),
        ("Missing", _missing_fields(item)),
        ("Next check", item.get("next_check") or "Review after earnings timing and fresh quote."),
    ]
    return _card(f"{index}. {item.get('ticker') or ''} {item.get('company_name') or ''}", fields)


def blocked_summary_card(title: str, tickers: list[str]) -> str:
    body = ", ".join(tickers) if tickers else "None."
    return f"<div class='q-card'><h3>{html.escape(title)}</h3><p>{html.escape(body)}</p></div>"


def order_card(item: dict[str, Any], *, index: int, sell: bool = False) -> str:
    ticket = item.get("ticket") if isinstance(item.get("ticket"), dict) else {}
    fields = [
        ("Side", "SELL" if sell else "BUY"),
        ("Quantity", ticket.get("quantity")),
        ("Limit price", _money(ticket.get("limit_price"))),
        ("Preview status", human_label(item.get("preview_status"))),
        ("Place status", human_label(item.get("place_status"))),
        ("Broker order ID", _redact(item.get("order_id"))),
        ("Qavorel order ID", item.get("qavorel_order_id")),
        ("News Provider", ticket.get("news_provider") or "unavailable"),
        ("News Gate", human_label(ticket.get("news_gate_status") or "unavailable")),
        ("Market", human_label(ticket.get("market_regime_label") or "unknown")),
        ("Sector", human_label(ticket.get("sector_regime_label") or "unknown")),
        ("Trend View", ticket.get("trend_view") or _sem(ticket, "trend_view")),
        ("Trade Action", ticket.get("trade_action") or _sem(ticket, "trade_action")),
        ("Execution Readiness", ticket.get("execution_readiness") or _sem(ticket, "execution_readiness")),
        ("Stop / R/R Basis", _rr_basis(ticket)),
        ("Event Reaction", ticket.get("news_reaction_state") or _sem(ticket, "news_reaction_state")),
        ("Sentiment gate", f"{human_label(ticket.get('sentiment_gate_status') or 'unavailable')} - {ticket.get('sentiment_gate_reason') or 'No sentiment reason recorded'}"),
        ("Quote source", f"{ticket.get('quote_provider') or ticket.get('sell_quote_provider') or 'Unavailable'} / {human_label(ticket.get('quote_realtime_status') or ticket.get('sell_quote_freshness') or 'unknown')}"),
        ("Environment", ticket.get("environment") or "sandbox"),
        ("Safety status", "Production endpoint used: false; live orders placed: 0"),
    ]
    if sell:
        fields.append(("Sell limit source", human_label(ticket.get("limit_price_source") or ticket.get("sell_limit_source"))))
    return _card(f"{index}. {ticket.get('ticker') or item.get('ticker') or ''}", fields)


def portfolio_card(item: dict[str, Any], *, index: int) -> str:
    fields = [
        ("Quantity", item.get("quantity")),
        ("Entry", _money(item.get("entry_price"))),
        ("Last", _money(item.get("last_price"))),
        ("P/L", _money(item.get("unrealized_pnl"))),
        ("Return", _pct(item.get("return_pct"))),
        ("Weight", _pct(item.get("portfolio_weight"))),
        ("Quote source", human_label(item.get("quote_provider") or item.get("quote_freshness") or "unavailable")),
        ("Trend View", item.get("trend_view") or _sem(item, "trend_view")),
        ("Trade Action", item.get("trade_action") or _sem(item, "trade_action")),
        ("Stop / R/R Basis", _rr_basis(item)),
        ("Event Reaction", item.get("news_reaction_state") or _sem(item, "news_reaction_state")),
        ("Market", human_label(item.get("market_regime_label") or "unknown")),
        ("Sector", human_label(item.get("sector_regime_label") or "unknown")),
        ("Sentiment alignment", human_label(item.get("sentiment_alignment") or item.get("sentiment_gate_status") or "unknown")),
        ("Fill assumption", item.get("fill_assumption") or "Sandbox assumed fill"),
    ]
    return _card(f"{index}. {item.get('ticker') or ''}", fields)


def failure_card(payload: dict[str, Any]) -> str:
    fields = [
        ("Failed profile", payload.get("profile") or payload.get("failed_profile")),
        ("Failed stage", payload.get("stage") or payload.get("failed_stage")),
        ("Scanner ran", payload.get("scanner_ran", False)),
        ("Broker preview ran", payload.get("preview_occurred", False)),
        ("Broker place ran", payload.get("place_occurred", False)),
        ("Production endpoint used", payload.get("production_endpoint_used", False)),
        ("Live orders placed", payload.get("live_orders_placed", 0)),
        ("Remediation", payload.get("next_command") or payload.get("remediation_command") or "Run profile doctor."),
    ]
    return _card("Failure Details", fields)


def provider_status_card(payload: dict[str, Any]) -> str:
    fields = [(str(k), human_label(v)) for k, v in payload.items()]
    return _card("Provider Status", fields)


def risk_note_card(text: str) -> str:
    return f"<div class='q-risk'><strong>Risk note:</strong> {html.escape(text)}</div>"


def _card(title: str, fields: list[tuple[str, Any]]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(label))}</th><td>{html.escape(str(_display_value(value)))}</td></tr>" for label, value in fields)
    return f"<div class='q-card'><h3>{html.escape(title.strip())}</h3><table>{rows}</table></div>"


def _display_value(value: Any) -> Any:
    if value is None or value == "":
        return "Unavailable"
    return value


def _sem(item: dict[str, Any], key: str) -> Any:
    semantics = item.get("decision_semantics") if isinstance(item.get("decision_semantics"), dict) else {}
    return semantics.get(key)


def _rr_basis(item: dict[str, Any]) -> str:
    semantics = item.get("decision_semantics") if isinstance(item.get("decision_semantics"), dict) else {}
    rr = item.get("reward_risk_framework") if isinstance(item.get("reward_risk_framework"), dict) else semantics.get("reward_risk_framework", {})
    return human_label(rr.get("displayed_rr_basis") or item.get("displayed_rr_basis") or "unavailable")


def _rr_display(item: dict[str, Any]) -> Any:
    semantics = item.get("decision_semantics") if isinstance(item.get("decision_semantics"), dict) else {}
    rr = item.get("reward_risk_framework") if isinstance(item.get("reward_risk_framework"), dict) else semantics.get("reward_risk_framework", {})
    if rr.get("displayed_rr") is not None:
        return f"{rr.get('displayed_rr')}R ({human_label(rr.get('displayed_rr_basis'))})"
    return item.get("reward_risk") or item.get("reward_risk_ratio") or "Unavailable"


def _stop_level(item: dict[str, Any], stop_key: str) -> str:
    semantics = item.get("decision_semantics") if isinstance(item.get("decision_semantics"), dict) else {}
    stops = item.get("stop_framework") if isinstance(item.get("stop_framework"), dict) else semantics.get("stop_framework", {})
    stop = stops.get(stop_key) if isinstance(stops.get(stop_key), dict) else {}
    return _money(stop.get("level")) if stop.get("level") is not None else "Unavailable"


def _money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "Unavailable"


def _pct(value: Any) -> str:
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "Unavailable"


def _zone(low: Any, high: Any) -> str:
    if low in {None, ""} or high in {None, ""}:
        return "Unavailable"
    return f"{_money(low)} - {_money(high)}"


def _redact(value: Any) -> str:
    text = str(value or "")
    if len(text) <= 6:
        return text or "Unavailable"
    return f"{text[:3]}...{text[-3:]}"


def _blocking_headline(item: dict[str, Any]) -> str:
    if str(item.get("catalyst_risk_label") or "").lower() != "severe negative catalyst":
        return "Not applicable"
    evidence = item.get("severe_negative_evidence") if isinstance(item.get("severe_negative_evidence"), dict) else {}
    headline = evidence.get("headline") or item.get("latest_material_headline")
    source = evidence.get("source") or ""
    return f"{headline} ({source})" if headline and source else "Manual review required - headline/source evidence incomplete"


def _sentiment_impact(item: dict[str, Any]) -> str:
    status = human_label(item.get("sentiment_gate_status") or "unavailable")
    boost = item.get("sentiment_boost")
    penalty = item.get("sentiment_penalty")
    reason = item.get("sentiment_gate_reason")
    if boost not in {None, "", 0, 0.0}:
        return f"{status}; +{boost} score boost"
    if penalty not in {None, "", 0, 0.0}:
        return f"{status}; -{penalty} penalty"
    return f"{status}; {reason}" if reason else status


def _missing_fields(item: dict[str, Any]) -> str:
    missing = item.get("setup_not_available_missing_fields") or item.get("setup_engine_missing_fields") or item.get("missing_technical_fields")
    if isinstance(missing, list) and missing:
        return ", ".join(str(value) for value in missing[:8])
    reason = item.get("setup_unavailable_reason") or item.get("setup_engine_fallback_reason")
    return str(reason or "Not applicable")
