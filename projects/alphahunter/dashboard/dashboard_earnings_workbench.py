"""Normalize earnings artifacts for the dashboard workbench."""

from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


OUT = Path("projects/alphahunter/output/dashboard/earnings")
STATE_JSON = OUT / "latest_earnings_dashboard_state.json"
STATE_HTML = OUT / "latest_earnings_dashboard_state.html"
ACTION_AUDIT_JSON = OUT / "latest_earnings_action_audit.json"
ACTION_AUDIT_HTML = OUT / "latest_earnings_action_audit.html"


@dataclass
class EarningsDashboardState:
    selected_date: str = "tomorrow"
    selected_session: str = "all"
    selected_source: str = "nasdaq"
    risk_mode: str = "conservative"
    no_hold_through: bool = True
    generated_at: str = ""
    freshness: str = "unknown"
    event_count: int = 0
    candidate_count: int = 0
    liquidity_passed_count: int = 0
    news_checked_count: int = 0
    setup_plan_count: int = 0
    analysis_only_count: int = 0
    post_event_watch_count: int = 0
    sandbox_preview_possible_count: int = 0
    blocked_count: int = 0
    live_orders_count: int = 0
    market_context: dict[str, Any] = field(default_factory=dict)
    sector_context: dict[str, Any] = field(default_factory=dict)
    setup_candidates: list[dict[str, Any]] = field(default_factory=list)
    analysis_only_candidates: list[dict[str, Any]] = field(default_factory=list)
    post_event_watch_candidates: list[dict[str, Any]] = field(default_factory=list)
    blocked_groups: list[dict[str, Any]] = field(default_factory=list)
    action_needed: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


LABELS = {
    "analysis_only": "Analysis only",
    "analysis_only_event_risk": "Analysis only - earnings event risk active",
    "blocked_hold_through_event": "Blocked - no-hold-through rule",
    "blocked_low_liquidity": "Blocked - low liquidity",
    "blocked_low_price": "Blocked - below minimum price",
    "blocked_missing_quote": "Blocked - quote unavailable",
    "blocked_wide_spread": "Blocked - spread too wide",
    "blocked_stale_quote": "Blocked - stale quote",
    "blocked_news_severe_negative": "Blocked - severe negative news",
    "blocked_invalid_plan": "Blocked - invalid setup plan",
    "setup_not_available": "Setup not available",
    "not_checked_early_block": "News not checked - blocked before news step",
    "passed": "Passed",
    "warning": "Warning",
    "stale": "Stale",
    "none": "No setup plan",
    "unknown": "Unknown / needs check",
}


def build_earnings_dashboard_state(
    *,
    summary: dict[str, Any],
    candidates_payload: dict[str, Any],
    setup_diagnostics: dict[str, Any],
    market_sentiment: dict[str, Any],
    sector_sentiment: dict[str, Any],
    freshness: str = "unknown",
    write: bool = True,
) -> dict[str, Any]:
    counts = summary.get("summary_counts") if isinstance(summary.get("summary_counts"), dict) else summary
    candidates = candidates_payload.get("candidates") if isinstance(candidates_payload.get("candidates"), list) else []
    target_date = str(candidates_payload.get("target_date") or summary.get("target_date") or "tomorrow")
    session = str(candidates_payload.get("session") or summary.get("session") or "all")
    source = str(candidates_payload.get("source") or summary.get("source") or "nasdaq")
    risk_mode = str(candidates_payload.get("risk_mode") or summary.get("risk_mode") or _first(candidates, "earnings_risk_mode") or "conservative")
    no_hold = bool(candidates_payload.get("no_hold_through_event", True))
    diagnostics_by_ticker = _diagnostics_by_ticker(setup_diagnostics)

    setup_rows: list[dict[str, Any]] = []
    analysis_rows: list[dict[str, Any]] = []
    post_event_rows: list[dict[str, Any]] = []
    blocked_groups: dict[str, list[str]] = defaultdict(list)
    blocked_details: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in candidates:
        if not isinstance(row, dict):
            continue
        view = _candidate_view(row, target_date=target_date, no_hold_through=no_hold, risk_mode=risk_mode, diagnostics=diagnostics_by_ticker.get(str(row.get("ticker") or "").upper(), {}), market_sentiment=market_sentiment)
        if view["is_blocked"]:
            blocked_groups[view["blocked_reason"]].append(view["ticker"])
            blocked_details[view["blocked_reason"]].append(view)
        elif view["sandbox_preview_possible"]:
            setup_rows.append(view)
        elif str(view["event_phase_raw"]).startswith("post_event"):
            post_event_rows.append(view)
        else:
            analysis_rows.append(view)

    blocked = [
        {
            "reason": reason,
            "count": len(tickers),
            "examples": tickers[:12],
            "candidates": blocked_details[reason][:12],
        }
        for reason, tickers in sorted(blocked_groups.items(), key=lambda item: (-len(item[1]), item[0]))
    ]

    setup_count = int(counts.get("full_setup_plans_generated") or counts.get("eligible_setup_plans") or len(setup_rows) or 0)
    liquidity_passed = int(counts.get("liquidity_passed") or sum(1 for row in candidates if str(row.get("liquidity_status")).lower() in {"passed", "pass"}))
    warnings: list[str] = list(candidates_payload.get("warnings") or [])
    if setup_count == 0 and liquidity_passed > 0:
        warnings.append("Liquidity passed candidates did not receive setup plans. Review setup diagnostics or run OHLCV rebuild.")
    if any(str(row.get("news_gate_status") or "").lower() in {"pending", "stale", "unavailable", "unknown"} for row in candidates):
        warnings.append("One or more earnings candidates have pending, stale, or unavailable news.")

    action_needed = _action_needed(
        liquidity_passed=liquidity_passed,
        setup_count=setup_count,
        analysis_rows=analysis_rows,
        warnings=warnings,
    )
    state = EarningsDashboardState(
        selected_date=target_date,
        selected_session=session,
        selected_source=source,
        risk_mode=risk_mode,
        no_hold_through=no_hold,
        generated_at=str(candidates_payload.get("generated_at") or summary.get("generated_at") or _now()),
        freshness=freshness,
        event_count=int(counts.get("events_found") or len(candidates_payload.get("events") or []) or 0),
        candidate_count=int(counts.get("candidates_considered") or len(candidates)),
        liquidity_passed_count=liquidity_passed,
        news_checked_count=int(counts.get("news_checked") or 0),
        setup_plan_count=setup_count,
        analysis_only_count=int(counts.get("analysis_only_event_risk") or len(analysis_rows)),
        post_event_watch_count=len(post_event_rows),
        sandbox_preview_possible_count=len([row for row in setup_rows if row.get("sandbox_preview_possible")]),
        blocked_count=sum(item["count"] for item in blocked),
        live_orders_count=int(counts.get("production_live_orders_placed") or 0),
        market_context=_market_context(market_sentiment),
        sector_context=_sector_context(sector_sentiment, candidates),
        setup_candidates=setup_rows,
        analysis_only_candidates=analysis_rows,
        post_event_watch_candidates=post_event_rows,
        blocked_groups=blocked or [{"reason": "No blocked candidate detail", "count": 0, "examples": [], "candidates": []}],
        action_needed=action_needed,
        warnings=_dedupe(warnings),
        errors=list(candidates_payload.get("errors") or []),
    ).to_dict()
    state["controlDefaults"] = {
        "date": target_date,
        "session": session,
        "risk_mode": risk_mode,
        "source": source,
        "min_price": float(candidates_payload.get("min_price") or 5),
        "min_dollar_volume": float(candidates_payload.get("min_dollar_volume") or 10_000_000),
        "include_unknown_time": True,
        "no_hold_through_event": no_hold,
    }
    state["summaryCards"] = _summary_cards(state)
    if write:
        write_earnings_dashboard_state(state)
    return state


def write_earnings_dashboard_state(payload: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    STATE_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    STATE_HTML.write_text(render_earnings_dashboard_state_html(payload), encoding="utf-8")


def write_earnings_action_audit(record: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": _now(), "latest_action": record, "records": [record]}
    ACTION_AUDIT_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</td></tr>"
        for key, value in record.items()
    )
    ACTION_AUDIT_HTML.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Action Audit</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}</style></head>"
        f"<body><h1>Qavorel Earnings Action Audit</h1><table>{rows}</table></body></html>",
        encoding="utf-8",
    )


def render_earnings_dashboard_state_html(payload: dict[str, Any]) -> str:
    cards = "".join(
        f"<div class='card'><strong>{html.escape(str(card.get('label')))}</strong><b>{html.escape(str(card.get('value')))}</b><span>{html.escape(str(card.get('meta')))}</span></div>"
        for card in payload.get("summaryCards", [])
    )
    setup = _rows(payload.get("setup_candidates", []), ["ticker", "company_name", "event_phase", "final_action", "next_step"])
    analysis = _rows(payload.get("analysis_only_candidates", []), ["ticker", "company_name", "event_phase", "reason", "next_step"])
    post = _rows(payload.get("post_event_watch_candidates", []), ["ticker", "company_name", "event_reaction_label", "final_action", "next_step"])
    blocked = "".join(
        f"<tr><td>{html.escape(str(item.get('reason')))}</td><td>{html.escape(str(item.get('count')))}</td><td>{html.escape(', '.join(item.get('examples') or []))}</td></tr>"
        for item in payload.get("blocked_groups", [])
    )
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Workbench State</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.card{border:1px solid #e5e7eb;border-radius:8px;padding:12px}.card b{display:block;font-size:24px;margin:6px 0}table{border-collapse:collapse;width:100%;margin:14px 0 28px}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head>"
        "<body><h1>Qavorel Earnings Analysis State</h1>"
        f"<p>Date: <strong>{html.escape(str(payload.get('selected_date')))}</strong> · Risk: {html.escape(str(payload.get('risk_mode')))} · No-hold-through: {html.escape(str(payload.get('no_hold_through')))}</p>"
        f"<div class='cards'>{cards}</div><h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
        f"<h2>Setup Candidates</h2>{setup}<h2>Analysis Only - Event Risk</h2>{analysis}<h2>Post-Earnings Reaction Watch</h2>{post}"
        f"<h2>Blocked / Skipped</h2><table><thead><tr><th>Reason</th><th>Count</th><th>Examples</th></tr></thead><tbody>{blocked}</tbody></table></body></html>"
    )


def _rows(rows: list[dict[str, Any]], keys: list[str]) -> str:
    head = "".join(f"<th>{html.escape(key.replace('_', ' ').title())}</th>" for key in keys)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(row.get(key) or '--'))}</td>" for key in keys) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body or f'<tr><td colspan={len(keys)}>None</td></tr>'}</tbody></table>"


def _candidate_view(
    row: dict[str, Any],
    *,
    target_date: str,
    no_hold_through: bool,
    risk_mode: str,
    diagnostics: dict[str, Any],
    market_sentiment: dict[str, Any],
) -> dict[str, Any]:
    ticker = str(row.get("ticker") or "--").upper()
    session_raw = str(row.get("report_session") or row.get("report_time") or row.get("time") or "unknown")
    phase_raw = str(row.get("event_phase") or _event_phase(row.get("report_date") or target_date, session_raw))
    phase = _label_phase(phase_raw)
    setup_available = bool(row.get("setup_plan_available")) or _has_plan(row)
    news_status = str(row.get("news_check_status") or row.get("news_gate_status") or "unknown")
    liquidity = str(row.get("liquidity_status") or "unknown")
    bucket = str(row.get("bucket") or row.get("machine_action") or row.get("final_action") or "analysis_only")
    hard_block = bucket.startswith("blocked_") and bucket != "blocked_hold_through_event"
    event_block = no_hold_through and (phase_raw.startswith("pre_event") or "pending" in phase_raw or phase_raw == "unknown_time")
    sandbox_possible = setup_available and not hard_block and not event_block and phase_raw.startswith("post_event")
    final_action = _final_action(row, setup_available=setup_available, event_block=event_block, sandbox_possible=sandbox_possible, hard_block=hard_block)
    reason = _reason(row, setup_available=setup_available, event_block=event_block, hard_block=hard_block, diagnostics=diagnostics)
    news_label = _news_label(news_status, row)
    blocked_reason = _blocked_reason(row, bucket, liquidity, setup_available, event_block, hard_block)
    is_blocked = bool(hard_block or (bucket == "blocked_hold_through_event" and risk_mode == "conservative"))
    current_price = _number_or_text(row.get("current_price") or row.get("price"))
    detail = {
        "event": {
            "ticker": ticker,
            "company": row.get("company_name") or row.get("company") or ticker,
            "report_date": row.get("report_date") or target_date,
            "report_session": _label(session_raw),
            "eps_estimate": row.get("eps_estimate") or row.get("epsEstimate") or "--",
            "revenue_estimate": row.get("revenue_estimate") or row.get("revenueEstimate") or "--",
            "source": row.get("source") or row.get("calendar_source") or "--",
            "event_phase": phase,
        },
        "quote": {
            "current_price": current_price,
            "volume": _number_or_text(row.get("volume")),
            "dollar_volume": _number_or_text(row.get("dollar_volume")),
            "spread": row.get("spread_bps") or row.get("spread") or "--",
            "liquidity": _label(liquidity),
            "provider": row.get("quote_provider") or "--",
            "freshness": _label(row.get("quote_freshness_status") or row.get("quote_status") or "unknown"),
        },
        "news": {
            "provider": row.get("news_provider_used") or row.get("news_provider") or "--",
            "headline": row.get("latest_material_headline") or _nested(row, ["latest_news", "top_headline"]) or "--",
            "gate": news_label,
            "reason": row.get("news_gate_reason") or "--",
        },
        "reaction": {
            "label": row.get("event_reaction_label") or "Reaction unavailable",
            "price_change": _number_or_text(row.get("price_change_pct")),
            "gap": _number_or_text(row.get("gap_pct")),
            "volume_reaction": row.get("relative_volume") or row.get("volume_confirmation_label") or "--",
        },
        "setup": {
            "status": _setup_status(row, diagnostics),
            "entry": _entry(row),
            "target_1": _number_or_text(row.get("target_1")),
            "target_2": _number_or_text(row.get("target_2")),
            "stop": _number_or_text(row.get("invalidation_level") or row.get("stop") or row.get("stop_loss")),
            "reward_risk": _number_or_text(row.get("reward_risk_from_current") or row.get("reward_risk_from_entry")),
            "missing_fields": diagnostics.get("missing_fields") or row.get("missing_fields") or [],
        },
        "sentiment": {
            "market": row.get("market_regime_label") or market_sentiment.get("market_regime_label") or "Unknown",
            "sector": row.get("sector_regime_label") or row.get("sector_sentiment_label") or "Unknown",
            "impact": row.get("sentiment_gate_status") or "Context only",
        },
        "safety": {
            "no_hold_through": "ON" if no_hold_through else "OFF",
            "production_endpoint_used": False,
            "live_orders_placed": 0,
            "broker_place_from_earnings_page": False,
        },
    }
    buttons = [
        {"label": "Open Ticker Analysis", "action": "open_ticker_analysis", "enabled": True, "href": f"../analysis/ticker/{ticker}/latest_ticker_analysis.html"},
        {"label": "Post-Event Recheck", "action": "post_event_earnings_recheck", "enabled": True, "reason": "Refresh quote/news/reaction/setup after event release."},
        {"label": "Run Sandbox Preview", "action": "sandbox_preview", "enabled": sandbox_possible, "reason": "Preview only through Execution Fill." if sandbox_possible else "Disabled until event risk clears and setup plan is complete."},
    ]
    return {
        "ticker": ticker,
        "company_name": row.get("company_name") or row.get("company") or ticker,
        "report_date": row.get("report_date") or target_date,
        "report_session": _label(session_raw),
        "event_phase": phase,
        "event_phase_raw": phase_raw,
        "current_price": current_price,
        "price_change_pct": _number_or_text(row.get("price_change_pct")),
        "gap_pct": _number_or_text(row.get("gap_pct")),
        "liquidity_status": _label(liquidity),
        "news_label": news_label,
        "setup_status": _setup_status(row, diagnostics),
        "event_reaction_label": detail["reaction"]["label"],
        "market_regime": detail["sentiment"]["market"],
        "sector_regime": detail["sentiment"]["sector"],
        "final_action": final_action,
        "reason": reason,
        "next_step": row.get("next_check") or row.get("next_step") or ("Run post-event recheck." if event_block else "Review setup diagnostics."),
        "buttons": buttons,
        "blockers": _as_list(row.get("blockers")) + ([blocked_reason] if blocked_reason and (hard_block or event_block) else []),
        "warnings": _as_list(row.get("warnings")),
        "is_blocked": is_blocked,
        "blocked_reason": blocked_reason,
        "sandbox_preview_possible": sandbox_possible,
        "detail": detail,
    }


def _summary_cards(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"key": "events", "label": "Events Found", "value": state["event_count"], "meta": "Calendar events for selected date", "filter": "all"},
        {"key": "candidates", "label": "Candidates Considered", "value": state["candidate_count"], "meta": "Deduped tickers scanned", "filter": "all"},
        {"key": "liquidity", "label": "Liquidity Passed", "value": state["liquidity_passed_count"], "meta": "Quote, price and dollar-volume checks", "filter": "analysis"},
        {"key": "news", "label": "News Checked", "value": state["news_checked_count"], "meta": "Catalyst gate attempts", "filter": "analysis"},
        {"key": "setup", "label": "Setup Plans Generated", "value": state["setup_plan_count"], "meta": "Complete entry/target/stop/R/R", "filter": "setup"},
        {"key": "analysis", "label": "Analysis Only", "value": state["analysis_only_count"], "meta": "Event-risk or incomplete setup", "filter": "analysis"},
        {"key": "post", "label": "Post-Event Watch", "value": state["post_event_watch_count"], "meta": "Reaction candidates to recheck", "filter": "post"},
        {"key": "preview", "label": "Sandbox Preview Possible", "value": state["sandbox_preview_possible_count"], "meta": "Preview only through Execution Fill", "filter": "setup"},
        {"key": "blocked", "label": "Blocked", "value": state["blocked_count"], "meta": "Grouped skipped candidates", "filter": "blocked"},
        {"key": "live", "label": "Live Orders", "value": state["live_orders_count"], "meta": "Live trading remains locked", "filter": "all"},
    ]


def _action_needed(*, liquidity_passed: int, setup_count: int, analysis_rows: list[dict[str, Any]], warnings: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if liquidity_passed > 0 and setup_count == 0:
        rows.append({"title": "No setup plan generated", "why": "Entry, targets, stop and R/R are unavailable for liquidity-passed names.", "action_type": "post_event_earnings_recheck", "action_label": "Run Post-Event Recheck"})
    pending_news = [row["ticker"] for row in analysis_rows if "pending" in str(row.get("news_label", "")).lower() or "stale" in str(row.get("news_label", "")).lower()]
    if pending_news:
        rows.append({"title": f"News pending for {', '.join(pending_news[:4])}", "why": "Event/catalyst risk is not confirmed.", "action_type": "post_event_earnings_recheck", "action_label": "Refresh News"})
    rows.append({"title": "No-hold-through active", "why": "Pre-event candidates remain analysis-only unless event risk is explicitly cleared.", "action_type": "post_event_earnings_recheck", "action_label": "View Safety Rule"})
    if warnings:
        rows.append({"title": "Earnings artifact needs review", "why": warnings[0], "action_type": "analyze_earnings_date", "action_label": "Analyze Earnings"})
    return rows[:5]


def _market_context(market: dict[str, Any]) -> dict[str, Any]:
    return {
        "market_regime": market.get("market_regime_label") or "Unknown",
        "spy_change": _number_or_text(market.get("spy_return_1d")),
        "vix_status": _number_or_text(market.get("vix_level")),
        "score": _number_or_text(market.get("market_sentiment_score")),
    }


def _sector_context(sector_payload: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    sectors = sector_payload.get("sectors") if isinstance(sector_payload.get("sectors"), list) else []
    ranked = sorted(sectors, key=lambda item: float(item.get("sector_sentiment_score") or 0), reverse=True)
    represented = sorted({str(row.get("sector_name") or row.get("sector") or "").strip() for row in candidates if str(row.get("sector_name") or row.get("sector") or "").strip()})
    return {
        "strongest_sector": ranked[0].get("sector_name") if ranked else "Unknown",
        "weakest_sector": ranked[-1].get("sector_name") if ranked else "Unknown",
        "represented_sectors": represented[:8],
    }


def _diagnostics_by_ticker(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    attempts = payload.get("attempts") if isinstance(payload.get("attempts"), list) else []
    return {str(item.get("ticker") or "").upper(): item for item in attempts if isinstance(item, dict)}


def _event_phase(report_date: Any, report_time: str) -> str:
    target = _parse_date(report_date)
    today = datetime.now(ZoneInfo("America/New_York")).date()
    time_text = str(report_time or "unknown").lower()
    if target is None:
        return "unknown"
    if target > today:
        return "pre_event"
    if target < today:
        return "post_event_next_day"
    if "pre" in time_text or "bmo" in time_text or "before" in time_text:
        return "event_today_premarket_reported" if datetime.now(ZoneInfo("America/New_York")).hour >= 9 else "event_today_premarket_pending"
    if "after" in time_text or "amc" in time_text:
        return "event_today_afterhours_reported" if datetime.now(ZoneInfo("America/New_York")).hour >= 18 else "event_today_afterhours_pending"
    return "unknown_time"


def _label_phase(value: str) -> str:
    mapping = {
        "pre_event": "Pre-event",
        "event_today_premarket_pending": "Premarket pending",
        "event_today_premarket_reported": "Premarket reported",
        "event_today_afterhours_pending": "Afterhours pending",
        "event_today_afterhours_reported": "Afterhours reported",
        "post_event_same_day": "Post-event same day",
        "post_event_next_day": "Post-event next day",
        "unknown_time": "Unknown time",
        "stale_event": "Stale event",
        "unknown": "Unknown",
    }
    return mapping.get(value, _label(value))


def _final_action(row: dict[str, Any], *, setup_available: bool, event_block: bool, sandbox_possible: bool, hard_block: bool) -> str:
    if sandbox_possible:
        return "Sandbox Preview Possible"
    if hard_block:
        return _label(row.get("user_facing_action") or row.get("final_action_display") or "Blocked")
    if event_block:
        return "Analysis only - no-hold-through rule active"
    if setup_available:
        return "Setup Watch"
    return "Setup not available - analysis only"


def _reason(row: dict[str, Any], *, setup_available: bool, event_block: bool, hard_block: bool, diagnostics: dict[str, Any]) -> str:
    if hard_block:
        return _label(row.get("bucket_reason") or row.get("user_facing_action") or row.get("final_action_display") or row.get("bucket") or "Blocked")
    if event_block:
        return "No-hold-through rule active; wait for post-event quote/news refresh."
    if not setup_available:
        reason = row.get("setup_unavailable_reason") or diagnostics.get("reason") or row.get("setup_plan_reason")
        missing = diagnostics.get("missing_fields") or row.get("missing_fields")
        if missing:
            return f"Setup plan incomplete; missing {', '.join(map(str, missing))}."
        return str(reason or "Setup plan was not generated; review OHLCV/setup diagnostics.")
    return "Quote, liquidity and setup evidence are available."


def _blocked_reason(row: dict[str, Any], bucket: str, liquidity: str, setup_available: bool, event_block: bool, hard_block: bool) -> str:
    if bucket.startswith("blocked_"):
        return LABELS.get(bucket, _label(bucket))
    if "low" in liquidity.lower():
        return "Blocked - low liquidity"
    if hard_block:
        return "Blocked"
    if event_block:
        return "Event-risk block"
    if not setup_available:
        return "No setup plan"
    return ""


def _news_label(status: str, row: dict[str, Any]) -> str:
    text = str(status or "unknown").lower()
    if text in {"not_checked_early_block", "not_checked"}:
        return "News not checked - blocked before news step"
    if text in {"passed", "checked", "fresh"}:
        return "Passed"
    if text == "stale":
        return "Stale - refresh required"
    if text in {"pending", "unknown"}:
        return "Pending"
    if text in {"unavailable", "failed"}:
        return "Unavailable"
    if row.get("latest_material_headline"):
        return _label(text)
    return _label(text)


def _setup_status(row: dict[str, Any], diagnostics: dict[str, Any]) -> str:
    if bool(row.get("setup_plan_available")) or _has_plan(row):
        return "Setup plan generated"
    diag = diagnostics.get("setup_status")
    if diag:
        return _label(diag)
    return LABELS.get(str(row.get("bucket") or ""), "No setup plan")


def _has_plan(row: dict[str, Any]) -> bool:
    return all(row.get(key) not in (None, "", "--") for key in ["ideal_entry_low", "ideal_entry_high", "target_1", "target_2", "invalidation_level"])


def _entry(row: dict[str, Any]) -> str:
    low = row.get("ideal_entry_low") or row.get("entry_low")
    high = row.get("ideal_entry_high") or row.get("entry_high")
    if low not in (None, "", "--") and high not in (None, "", "--"):
        return f"{_number_or_text(low)} - {_number_or_text(high)}"
    return "--"


def _label(value: Any) -> str:
    text = str(value if value not in (None, "") else "unknown")
    lowered = text.lower()
    if lowered in LABELS:
        return LABELS[lowered]
    return text.replace("_", " ").replace("-", " ").strip().title().replace("R/R", "R/R")


def _parse_date(value: Any) -> date | None:
    try:
        text = str(value or "")
        if text in {"today", "tomorrow"}:
            today = datetime.now(ZoneInfo("America/New_York")).date()
            return today if text == "today" else date.fromordinal(today.toordinal() + 1)
        return date.fromisoformat(text[:10])
    except Exception:
        return None


def _nested(row: dict[str, Any], path: list[str]) -> Any:
    current: Any = row
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if value in (None, ""):
        return []
    return [str(value)]


def _number_or_text(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    return value if value not in (None, "") else "--"


def _first(rows: list[dict[str, Any]], key: str) -> Any:
    for row in rows:
        if isinstance(row, dict) and row.get(key) not in (None, ""):
            return row.get(key)
    return None


def _dedupe(values: list[str]) -> list[str]:
    seen = set()
    out = []
    for value in values:
        text = str(value)
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _now() -> str:
    return datetime.now(ZoneInfo("America/New_York")).replace(microsecond=0).isoformat()
