"""Earnings Calendar Universe Mode for Qavorel."""

from __future__ import annotations

import html
import json
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.nightly.earnings_setup.earnings_setup_pipeline import run_earnings_setup_pipeline
from projects.alphahunter.nightly.data_fetcher import ProviderRouterDataFetcher
from projects.alphahunter.nightly.providers.provider_types import TickerData

from .earnings_calendar_normalizer import event_from_dict
from .earnings_calendar_quality import build_earnings_diagnostics, build_earnings_quality
from .earnings_calendar_sources import fetch_fmp_earnings, fetch_nasdaq_earnings
from .earnings_calendar_types import EarningsEvent, EarningsSourceResult

OUT = Path("projects/alphahunter/output/data/earnings_calendar")
RAW_NASDAQ_JSON = OUT / "latest_earnings_raw_nasdaq.json"
RAW_NASDAQ_HTML = OUT / "latest_earnings_raw_nasdaq.html"
NORMALIZED_JSON = OUT / "latest_earnings_normalized.json"
CALENDAR_HTML = OUT / "latest_earnings_calendar.html"
CANDIDATES_JSON = OUT / "latest_earnings_candidates.json"
CANDIDATES_HTML = OUT / "latest_earnings_candidates.html"
SUMMARY_JSON = OUT / "latest_earnings_summary.json"
DIAGNOSTICS_JSON = OUT / "latest_earnings_diagnostics.json"
DIAGNOSTICS_HTML = OUT / "latest_earnings_diagnostics.html"
QUALITY_JSON = OUT / "latest_earnings_quality.json"
QUALITY_HTML = OUT / "latest_earnings_quality.html"

NY = ZoneInfo("America/New_York")


def parse_earnings_date(value: str | date, *, today: date | None = None) -> date:
    if isinstance(value, date):
        return value
    text = str(value or "").strip().lower()
    base = today or datetime.now(NY).date()
    if text == "today":
        return base
    if text == "tomorrow":
        return base + timedelta(days=1)
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("earnings date must be today, tomorrow, or YYYY-MM-DD") from exc


def get_earnings_events_for_date(
    target_date: str | date,
    *,
    source: str = "nasdaq",
    session: str = "all",
    provider_mode: str = "live",
    max_fmp_calls: int | None = 25,
    http_get: Any | None = None,
    provider_config: dict[str, Any] | None = None,
) -> list[EarningsEvent]:
    result = load_earnings_events_for_date(
        target_date,
        source=source,
        session=session,
        provider_mode=provider_mode,
        max_fmp_calls=max_fmp_calls,
        http_get=http_get,
        provider_config=provider_config,
    )
    if not result.success:
        raise RuntimeError("; ".join(result.errors or ["earnings calendar source failed"]))
    return result.events


def load_earnings_events_for_date(
    target_date: str | date,
    *,
    source: str = "nasdaq",
    session: str = "all",
    provider_mode: str = "live",
    max_fmp_calls: int | None = 25,
    http_get: Any | None = None,
    provider_config: dict[str, Any] | None = None,
) -> EarningsSourceResult:
    parsed_date = parse_earnings_date(target_date)
    OUT.mkdir(parents=True, exist_ok=True)
    primary = (source or "nasdaq").lower()
    if primary == "local-cache":
        cached = _load_cached_events(parsed_date)
        return EarningsSourceResult("local-cache", bool(cached), filter_events_by_session(cached, session), warnings=[] if cached else ["No local earnings calendar cache was available."])
    if provider_mode in {"cache-only", "local-outputs-only"}:
        cached = _load_cached_events(parsed_date)
        return EarningsSourceResult("local-cache", bool(cached), filter_events_by_session(cached, session), warnings=[] if cached else ["No local earnings calendar cache was available."])
    if provider_mode == "cache-first":
        cached = _load_cached_events(parsed_date)
        if cached:
            return EarningsSourceResult("local-cache", True, filter_events_by_session(cached, session), warnings=["Loaded earnings calendar from local cache before live source."])
    attempts: list[EarningsSourceResult] = []
    if primary == "nasdaq":
        attempts.append(fetch_nasdaq_earnings(parsed_date, http_get=http_get))
        if attempts[-1].raw_payload is not None:
            _write_raw("nasdaq", attempts[-1])
        if not attempts[-1].success and max_fmp_calls and max_fmp_calls > 0:
            attempts.append(fetch_fmp_earnings(parsed_date, provider_config=_fmp_budget_config(provider_config, max_fmp_calls)))
    elif primary == "fmp":
        attempts.append(fetch_fmp_earnings(parsed_date, provider_config=_fmp_budget_config(provider_config, max_fmp_calls)))
    else:
        return EarningsSourceResult(primary, False, errors=[f"unsupported earnings calendar source: {source}"])
    selected = next((item for item in attempts if item.success), attempts[-1] if attempts else EarningsSourceResult(primary, False))
    selected.events = filter_events_by_session(selected.events, session)
    _write_normalized(selected.events, parsed_date, selected.source)
    return selected


def filter_events_by_session(events: list[EarningsEvent], session: str) -> list[EarningsEvent]:
    selected = str(session or "all").lower()
    if selected == "all":
        return events
    return [event for event in events if event.report_time == selected]


def run_earnings_calendar_analysis(
    *,
    target_date: str | date,
    source: str = "nasdaq",
    session: str = "all",
    top_n: int = 25,
    min_dollar_volume: float = 10_000_000,
    min_price: float = 5,
    max_spread_bps: float | None = None,
    no_hold_through_event: bool = True,
    risk_mode: str = "conservative",
    analysis_only: bool = True,
    allow_sandbox_paper: bool = False,
    include_unknown_time: bool = True,
    provider_mode: str = "live",
    max_fmp_calls: int | None = 25,
    seed_tickers: str | list[str] | None = None,
    quote_lookup: Any | None = None,
    http_get: Any | None = None,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parsed_date = parse_earnings_date(target_date)
    warnings: list[str] = []
    errors: list[str] = []
    if parsed_date.weekday() >= 5:
        warnings.append("Target date is not a regular trading day.")
    result = load_earnings_events_for_date(
        parsed_date,
        source=source,
        session=session,
        provider_mode=provider_mode,
        max_fmp_calls=max_fmp_calls,
        http_get=http_get,
        provider_config=provider_config,
    )
    fallback_attempts = [result.source] if result.source != source else []
    if not result.success:
        errors.extend(result.errors or ["earnings calendar source failed"])
    events = result.events if result.success else []
    events = _merge_seed_events(events, seed_tickers, parsed_date)
    if not include_unknown_time:
        events = [event for event in events if event.report_time != "unknown"]
    events = events[: max(0, int(top_n or 25))]
    candidates = build_earnings_candidates(
        events,
        min_price=min_price,
        min_dollar_volume=min_dollar_volume,
        max_spread_bps=max_spread_bps,
        no_hold_through_event=no_hold_through_event,
        risk_mode=risk_mode,
        analysis_only=analysis_only,
        allow_sandbox_paper=allow_sandbox_paper,
        quote_lookup=quote_lookup,
        provider_mode=provider_mode,
        max_fmp_calls=max_fmp_calls,
        provider_config=provider_config,
    )
    setup_payload = run_earnings_setup_pipeline(
        candidates,
        no_hold_through_event=no_hold_through_event,
        risk_mode=risk_mode,
        allow_sandbox_paper=allow_sandbox_paper,
        provider_config=provider_config,
    )
    candidates = finalize_earnings_candidate_fields(setup_payload.get("candidates", candidates))
    summary_counts = build_earnings_summary_counts(events=events, candidates=candidates)
    summary_counts["events_found"] = len(result.events)
    diagnostics = build_earnings_diagnostics(
        target_date=parsed_date.isoformat(),
        source_used=result.source if result.success else None,
        fallback_attempts=fallback_attempts,
        raw_event_count=len(events),
        normalized_event_count=len(result.events),
        session_filter_count=len(events),
        candidates=candidates,
        errors=errors,
        warnings=warnings + result.warnings,
    )
    diagnostics["summary_counts"] = summary_counts
    setup_refresh = setup_payload.get("setup_refresh", {}) if isinstance(setup_payload, dict) else {}
    diagnostics["earnings_setup_refresh"] = setup_refresh.get("summary", {})
    diagnostics["earnings_setup_output_paths"] = setup_payload.get("output_paths", {}) if isinstance(setup_payload, dict) else {}
    quality = build_earnings_quality({"candidates": candidates, "merge_requested": False})
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "mode": "earnings_calendar",
        "target_date": parsed_date.isoformat(),
        "source": result.source,
        "source_url": result.source_url,
        "session": session,
        "top_n": int(top_n or 25),
        "events": [event.to_dict() for event in events],
        "candidates": candidates,
        "summary_counts": summary_counts,
        "earnings_setup": setup_payload,
        "diagnostics": diagnostics,
        "quality": quality,
        "warnings": warnings + result.warnings,
        "errors": errors,
        "success": bool(result.success and not errors),
    }
    write_earnings_outputs(payload)
    return payload


def build_earnings_candidates(
    events: list[EarningsEvent],
    *,
    min_price: float,
    min_dollar_volume: float,
    max_spread_bps: float | None,
    no_hold_through_event: bool,
    risk_mode: str,
    analysis_only: bool,
    allow_sandbox_paper: bool,
    quote_lookup: Any | None = None,
    provider_mode: str = "live",
    max_fmp_calls: int | None = 25,
    provider_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    provider_config_path = (provider_config or {}).get("provider_config_file") or (provider_config or {}).get("_runtime_provider_config_file")
    fetcher = None if quote_lookup else ProviderRouterDataFetcher(provider_config_path, provider_mode=provider_mode, max_fmp_calls=max_fmp_calls, total_tickers=len(events))
    rows: list[dict[str, Any]] = []
    tomorrow = datetime.now(NY).date() + timedelta(days=1)
    for event in events:
        quote, quote_error = _load_quote(event.ticker, quote_lookup=quote_lookup, fetcher=fetcher)
        row = _base_candidate(event)
        row.update(_quote_fields(quote))
        if quote_error:
            row["warnings"].append(quote_error)
        _apply_liquidity_and_risk(
            row,
            target_is_tomorrow=event.report_date == tomorrow,
            min_price=min_price,
            min_dollar_volume=min_dollar_volume,
            max_spread_bps=max_spread_bps,
            no_hold_through_event=no_hold_through_event,
            risk_mode=risk_mode,
            analysis_only=analysis_only,
            allow_sandbox_paper=allow_sandbox_paper,
        )
        _apply_candidate_contract_fields(row)
        rows.append(row)
    rows.sort(key=lambda item: (_action_rank(item.get("final_action")), -(item.get("setup_score") or 0), item.get("ticker") or ""))
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return rows


def write_earnings_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    CANDIDATES_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    CANDIDATES_HTML.write_text(render_earnings_candidates_html(payload), encoding="utf-8")
    SUMMARY_JSON.write_text(json.dumps({"generated_at": payload.get("generated_at"), "target_date": payload.get("target_date"), "summary_counts": payload.get("summary_counts", {})}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    CALENDAR_HTML.write_text(render_earnings_calendar_html(payload), encoding="utf-8")
    diagnostics = payload.get("diagnostics", {})
    DIAGNOSTICS_JSON.write_text(json.dumps(diagnostics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    DIAGNOSTICS_HTML.write_text(render_earnings_diagnostics_html(diagnostics), encoding="utf-8")
    quality = payload.get("quality", {})
    QUALITY_JSON.write_text(json.dumps(quality, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    QUALITY_HTML.write_text(render_earnings_diagnostics_html(quality).replace("Earnings Diagnostics", "Earnings Quality"), encoding="utf-8")
    return {
        "candidates_json": str(CANDIDATES_JSON),
        "candidates_html": str(CANDIDATES_HTML),
        "summary_json": str(SUMMARY_JSON),
        "calendar_html": str(CALENDAR_HTML),
        "diagnostics_json": str(DIAGNOSTICS_JSON),
        "diagnostics_html": str(DIAGNOSTICS_HTML),
        "quality_json": str(QUALITY_JSON),
        "quality_html": str(QUALITY_HTML),
    }


def render_earnings_candidates_html(payload: dict[str, Any]) -> str:
    target = payload.get("target_date")
    counts = payload.get("summary_counts", {}) if isinstance(payload.get("summary_counts"), dict) else {}
    summary_rows = "".join(f"<tr><th>{html.escape(str(key).replace('_', ' ').title())}</th><td>{html.escape(str(value))}</td></tr>" for key, value in counts.items())
    rows = ""
    for item in payload.get("candidates", []):
        early_blocked = item.get("eligible_for_setup_engine") is False
        setup_cell = "Not evaluated - blocked before setup engine" if early_blocked else html.escape(str(item.get("setup_plan_status") or item.get("setup_engine_status") or ""))
        news_cell = html.escape(str(item.get("news_check_status") or item.get("news_gate_status") or ""))
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('rank') or ''))}</td>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('company_name') or ''))}</td>"
            f"<td>{html.escape(str(item.get('report_time') or ''))}</td>"
            f"<td>{_money(item.get('current_price'))}</td>"
            f"<td>{html.escape(str(item.get('user_facing_action') or item.get('final_action_display') or item.get('final_action') or ''))}</td>"
            f"<td>{html.escape(str(item.get('liquidity_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quote_provider') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quote_realtime_status') or item.get('quote_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('ohlcv_provider') or ''))}</td>"
            f"<td>{html.escape(str(item.get('ohlcv_freshness_status') or ''))}</td>"
            f"<td>{setup_cell}</td>"
            f"<td>{'' if early_blocked else html.escape(str(item.get('setup_score') or ''))}</td>"
            f"<td>{news_cell}</td>"
            f"<td>{html.escape(str(item.get('earnings_risk_mode') or ''))}</td>"
            f"<td>{html.escape(str(item.get('hold_through_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('setup_unavailable_reason') or item.get('setup_engine_fallback_reason') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='17'>No earnings candidates.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Candidates</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}.meta{color:#64748b}</style></head>"
        f"<body><h1>{PRODUCT_BRAND} Earnings Candidates - {html.escape(str(target))}</h1>"
        "<p class='meta'>Research workflow output only. Final action is not a buy/sell instruction.</p>"
        f"<h2>Summary</h2><table>{summary_rows}</table>"
        "<h2>Candidate Detail</h2><table><thead><tr><th>#</th><th>Ticker</th><th>Company</th><th>Report Time</th><th>Price</th><th>Action</th><th>Liquidity</th><th>Quote Provider</th><th>Quote Status</th><th>OHLCV Provider</th><th>OHLCV Status</th><th>Setup</th><th>Setup Score</th><th>News</th><th>Risk Mode</th><th>Hold Through</th><th>Setup Reason</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def render_earnings_calendar_html(payload: dict[str, Any]) -> str:
    rows = ""
    for event in payload.get("events", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(event.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(event.get('company_name') or ''))}</td>"
            f"<td>{html.escape(str(event.get('report_date') or ''))}</td>"
            f"<td>{html.escape(str(event.get('report_time') or ''))}</td>"
            f"<td>{html.escape(str(event.get('eps_estimate') or ''))}</td>"
            f"<td>{html.escape(str(event.get('revenue_estimate') or ''))}</td>"
            f"<td>{html.escape(str(event.get('source') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No earnings events.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Calendar</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head>"
        f"<body><h1>{PRODUCT_BRAND} Earnings Calendar - {html.escape(str(payload.get('target_date')))}</h1>"
        "<table><thead><tr><th>Ticker</th><th>Company</th><th>Date</th><th>Time</th><th>EPS Est.</th><th>Revenue Est.</th><th>Source</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def render_earnings_diagnostics_html(payload: dict[str, Any]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</td></tr>" for key, value in payload.items())
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Diagnostics</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}</style></head>"
        f"<body><h1>{PRODUCT_BRAND} Earnings Diagnostics</h1><table>{rows}</table></body></html>"
    )


def _write_raw(source: str, result: EarningsSourceResult) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if source == "nasdaq":
        RAW_NASDAQ_JSON.write_text(json.dumps(result.raw_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        RAW_NASDAQ_HTML.write_text(
            "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Raw Nasdaq Earnings</title></head><body><pre>"
            + html.escape(json.dumps(result.raw_payload, indent=2, sort_keys=True))
            + "</pre></body></html>",
            encoding="utf-8",
        )


def _write_normalized(events: list[EarningsEvent], target_date: date, source: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {**brand_metadata(), "generated_at": _now(), "target_date": target_date.isoformat(), "source": source, "events": [event.to_dict() for event in events]}
    NORMALIZED_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_cached_events(target_date: date) -> list[EarningsEvent]:
    if not NORMALIZED_JSON.exists():
        return []
    try:
        payload = json.loads(NORMALIZED_JSON.read_text(encoding="utf-8"))
    except Exception:
        return []
    if payload.get("target_date") != target_date.isoformat():
        return []
    return [event_from_dict(item) for item in payload.get("events", []) if isinstance(item, dict)]


def _merge_seed_events(events: list[EarningsEvent], seed_tickers: str | list[str] | None, target_date: date) -> list[EarningsEvent]:
    if not seed_tickers:
        return events
    values = seed_tickers.split(",") if isinstance(seed_tickers, str) else seed_tickers
    by_ticker = {event.ticker: event for event in events}
    for value in values:
        ticker = str(value or "").strip().upper()
        if ticker and ticker not in by_ticker:
            by_ticker[ticker] = EarningsEvent(ticker=ticker, company_name=ticker, report_date=target_date, report_time="unknown", source="manual-seed", source_confidence="unknown", warnings=["manual earnings seed ticker"])
    return sorted(by_ticker.values(), key=lambda item: item.ticker)


def _load_quote(ticker: str, *, quote_lookup: Any | None, fetcher: ProviderRouterDataFetcher | None) -> tuple[Any | None, str | None]:
    try:
        if quote_lookup:
            return quote_lookup(ticker), None
        if fetcher:
            return fetcher.router.fetch_ticker(ticker), None
    except Exception as exc:
        return None, f"quote unavailable: {type(exc).__name__}"
    return None, "quote unavailable"


def _base_candidate(event: EarningsEvent) -> dict[str, Any]:
    return {
        "ticker": event.ticker,
        "company_name": event.company_name,
        "report_date": event.report_date.isoformat(),
        "report_time": event.report_time,
        "raw_report_time": event.raw_report_time,
        "eps_estimate": event.eps_estimate,
        "revenue_estimate": event.revenue_estimate,
        "source": event.source,
        "source_confidence": event.source_confidence,
        "source_url": event.source_url,
        "earnings_risk_mode": "",
        "hold_through_status": "",
        "final_action": "analysis_only",
        "bucket": "analysis_only_event_risk",
        "machine_action": "analysis_only",
        "user_facing_action": "Analysis only - earnings event risk active",
        "bucket_reason": "earnings event risk requires manual review",
        "eligible_for_news_check": True,
        "eligible_for_setup_engine": True,
        "eligible_for_email_main_cards": False,
        "eligible_for_sandbox": False,
        "eligible_for_production_live": False,
        "news_check_status": "pending",
        "setup_plan_status": "pending",
        "setup_score_source": "not evaluated",
        "final_action_display": "Analysis only - earnings event risk active",
        "quote_status": "unknown",
        "liquidity_status": "unknown",
        "price_filter_status": "unknown",
        "final_liquidity_action": "unknown",
        "setup_score": None,
        "risk_score": 0,
        "warnings": list(event.warnings),
        "errors": list(event.errors),
    }


def _quote_fields(quote: Any | None) -> dict[str, Any]:
    if quote is None:
        return {"quote_status": "missing"}
    if isinstance(quote, TickerData):
        latest = quote.latest_price
        avg_volume = quote.average_volume
        history = quote.price_history or []
        if avg_volume is None and history:
            vols = [float(row.get("volume") or 0) for row in history[-20:] if row.get("volume")]
            avg_volume = sum(vols) / len(vols) if vols else None
        return {
            "quote_status": "available" if latest else "missing",
            "current_price": latest,
            "company_name": quote.company_name,
            "sector": quote.sector,
            "industry": quote.industry,
            "exchange": quote.exchange,
            "average_volume": avg_volume,
            "dollar_volume": (latest * avg_volume) if latest and avg_volume else None,
            "price_history": history,
            "price_freshness": "fresh",
            "quote_provider": (quote.data_quality or {}).get("quote_provider") or (quote.provider_sources.get("latest_price") or {}).get("provider"),
            "quote_realtime_status": (quote.data_quality or {}).get("quote_realtime_status"),
            "quote_freshness_status": (quote.data_quality or {}).get("quote_freshness_status") or "fresh",
        }
    if isinstance(quote, dict):
        current = _number(quote.get("current_price") or quote.get("latest_price") or quote.get("price"))
        avg_volume = _number(quote.get("average_volume") or quote.get("avgVolume"))
        volume = _number(quote.get("volume"))
        bid = _number(quote.get("bid"))
        ask = _number(quote.get("ask"))
        spread = ((ask - bid) / current * 10000) if bid and ask and current else None
        fields = {
            "quote_status": "available" if current else "missing",
            "current_price": current,
            "company_name": quote.get("company_name") or quote.get("name"),
            "sector": quote.get("sector"),
            "industry": quote.get("industry"),
            "exchange": quote.get("exchange"),
            "average_volume": avg_volume,
            "volume": volume,
            "dollar_volume": _number(quote.get("dollar_volume")) or (current * (avg_volume or volume) if current and (avg_volume or volume) else None),
            "spread_bps": spread,
            "price_history": quote.get("price_history") or [],
            "price_freshness": quote.get("price_freshness") or "fresh",
            "quote_provider": quote.get("quote_provider"),
            "quote_realtime_status": quote.get("realtime_status") or quote.get("quote_realtime_status"),
            "quote_freshness_status": quote.get("quote_freshness_status") or quote.get("price_freshness") or "fresh",
        }
        return {key: value for key, value in fields.items() if value is not None}
    return {"quote_status": "missing"}


def _apply_plan_fields(row: dict[str, Any]) -> None:
    current = _number(row.get("current_price"))
    if not current:
        return
    atr = _atr(row.get("price_history") or []) or current * 0.025
    entry_low = current - min(atr * 0.25, current * 0.01)
    entry_high = current + min(atr * 0.25, current * 0.01)
    invalidation = max(0.01, current - max(atr, current * 0.03))
    target_1 = current + max(atr, current * 0.03)
    target_2 = current + max(atr * 2, current * 0.06)
    risk = current - invalidation
    reward = target_2 - current
    row.update(
        {
            "signal": "Watch",
            "setup_type": "Earnings Calendar Setup",
            "plan_status": "Entry Zone Active",
            "readiness_badge": "Entry Zone Active",
            "ready_to_enter": True,
            "ideal_entry_low": round(entry_low, 2),
            "ideal_entry_high": round(entry_high, 2),
            "entry_zone": f"${entry_low:.2f} - ${entry_high:.2f}",
            "target_1": round(target_1, 2),
            "target_2": round(target_2, 2),
            "invalidation_level": round(invalidation, 2),
            "reward_risk": round(reward / risk, 2) if risk > 0 else None,
            "rr_from_current_price_to_target_2": round(reward / risk, 2) if risk > 0 else None,
            "time_horizon": "1-5 trading days around earnings risk window",
            "activation_trigger": "Review only after confirming earnings timing, spread, and event-risk policy.",
            "next_action_condition": "Validate quote/liquidity and avoid holding through earnings unless explicitly overridden.",
            "atr_check": "Realistic",
            "volume_confirmation": "Positive" if row.get("dollar_volume") else "Unknown",
            "relative_strength": "Peer-relative unavailable",
            "event_risk": "High earnings event risk",
            "plan_geometry_status": "valid",
            "complete_research_setup": True,
        }
    )


def _apply_liquidity_and_risk(
    row: dict[str, Any],
    *,
    target_is_tomorrow: bool,
    min_price: float,
    min_dollar_volume: float,
    max_spread_bps: float | None,
    no_hold_through_event: bool,
    risk_mode: str,
    analysis_only: bool,
    allow_sandbox_paper: bool,
) -> None:
    current = _number(row.get("current_price"))
    dollar_volume = _number(row.get("dollar_volume"))
    spread = _number(row.get("spread_bps"))
    row["earnings_risk_mode"] = risk_mode
    row["hold_through_status"] = "no_hold_through_event_enabled" if no_hold_through_event else "hold_through_override_enabled"
    row["risk_score"] = _risk_score(row)
    if current is None:
        _block(row, "blocked_missing_quote", "missing_quote", early_block=True)
        return
    if current < float(min_price):
        _block(row, "blocked_low_price", "below_min_price", early_block=True)
        return
    if dollar_volume is None or dollar_volume < float(min_dollar_volume):
        _block(row, "blocked_low_liquidity", "below_min_dollar_volume", early_block=True)
        return
    if max_spread_bps is not None and spread is not None and spread > float(max_spread_bps):
        _block(row, "blocked_wide_spread", "spread_too_wide", early_block=True)
        return
    row["liquidity_status"] = "passed"
    row["price_filter_status"] = "passed"
    row["final_liquidity_action"] = "passed"
    row["setup_score"] = _setup_score(row)
    row["setup_score_source"] = "fallback"
    report_time = row.get("report_time")
    if no_hold_through_event and target_is_tomorrow:
        if report_time == "premarket":
            _block(row, "blocked_hold_through_event", "premarket_earnings_tomorrow", early_block=False)
            return
        if report_time == "unknown" and risk_mode == "conservative":
            _block(row, "blocked_hold_through_event", "unknown_report_time_conservative", early_block=False)
            return
    if analysis_only:
        row["final_action"] = "analysis_only"
        row["readiness_badge"] = "Watch-First"
        row["ready_to_enter"] = False
        return
    if allow_sandbox_paper:
        row["final_action"] = "sandbox_place_eligible"
        row["readiness_badge"] = "Entry Zone Active"
        row["ready_to_enter"] = True
        return
    row["final_action"] = "setup_review"
    row["readiness_badge"] = "Watch-First"
    row["ready_to_enter"] = False


def _block(row: dict[str, Any], action: str, reason: str, *, early_block: bool = False) -> None:
    row["final_action"] = action
    row["final_liquidity_action"] = action
    row["readiness_badge"] = "Watch-First"
    row["ready_to_enter"] = False
    row["bucket_reason"] = reason
    if early_block:
        row["eligible_for_news_check"] = False
        row["eligible_for_setup_engine"] = False
        row["eligible_for_email_main_cards"] = False
        row["news_check_status"] = "not_checked_early_block"
        row["news_gate_status"] = "not_checked_early_block"
        row["news_gate_reason"] = "candidate blocked before news check"
        row["latest_news_checked"] = False
        row["catalyst_risk_label"] = "News not checked - blocked before news step"
        row["setup_plan_status"] = "not_evaluated_early_block"
        row["setup_score_source"] = "not evaluated"
        row["setup_score"] = None
    row.setdefault("warnings", []).append(reason)


USER_ACTION_LABELS = {
    "eligible_setup": "Eligible setup - review event risk",
    "analysis_only_event_risk": "Analysis only - earnings event risk active",
    "blocked_hold_through_event": "Blocked - no-hold-through earnings rule",
    "blocked_low_price": "Blocked - below minimum price",
    "blocked_low_liquidity": "Blocked - liquidity below threshold",
    "blocked_missing_quote": "Blocked - quote unavailable",
    "blocked_wide_spread": "Blocked - spread too wide",
    "blocked_stale_quote": "Blocked - quote stale",
    "blocked_news_severe_negative": "Blocked - severe negative news",
    "blocked_invalid_plan": "Blocked - setup plan unavailable",
    "setup_not_available": "Setup not available - analysis only",
}


EARLY_BLOCK_BUCKETS = {"blocked_low_price", "blocked_low_liquidity", "blocked_missing_quote", "blocked_wide_spread", "blocked_stale_quote"}


def finalize_earnings_candidate_fields(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    finalized = []
    for row in candidates:
        item = dict(row)
        _apply_candidate_contract_fields(item)
        _normalize_severe_negative_evidence(item)
        finalized.append(item)
    finalized.sort(key=lambda item: (_action_rank(item.get("machine_action") or item.get("final_action")), -(item.get("setup_score") or 0), item.get("ticker") or ""))
    for index, row in enumerate(finalized, start=1):
        row["rank"] = index
    return finalized


def _apply_candidate_contract_fields(row: dict[str, Any]) -> None:
    action = str(row.get("final_action") or "analysis_only")
    setup_status = str(row.get("setup_engine_status") or row.get("setup_plan_status") or "").lower()
    early = action in EARLY_BLOCK_BUCKETS or row.get("eligible_for_setup_engine") is False
    if early:
        bucket = action if action in EARLY_BLOCK_BUCKETS else "blocked_missing_quote"
        row["eligible_for_news_check"] = False
        row["eligible_for_setup_engine"] = False
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = "not_evaluated_early_block"
        row["setup_score_source"] = "not evaluated"
        row["setup_score"] = None
        row["news_check_status"] = "not_checked_early_block"
        row["news_gate_status"] = row.get("news_gate_status") or "not_checked_early_block"
        row["news_gate_reason"] = row.get("news_gate_reason") or "candidate blocked before news check"
        row["latest_news_checked"] = False
    elif action == "blocked_news_severe_negative" or int(_number(row.get("severe_negative_count")) or 0) > 0 and row.get("news_gate_status") == "blocked":
        bucket = "blocked_news_severe_negative"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = _setup_plan_status(row)
        row["setup_score_source"] = _setup_score_source(row)
        row["news_check_status"] = "checked"
    elif row.get("setup_plan_available") or setup_status == "full":
        bucket = "eligible_setup"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = True
        row["setup_plan_status"] = "generated"
        row["setup_score_source"] = "full setup engine"
        row["news_check_status"] = row.get("news_check_status") or ("checked" if row.get("latest_news_checked") else "pending")
    elif action == "blocked_hold_through_event":
        bucket = "blocked_hold_through_event"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = _setup_plan_status(row)
        row["setup_score_source"] = _setup_score_source(row)
        row["news_check_status"] = row.get("news_check_status") or ("checked" if row.get("latest_news_checked") else "pending")
    elif action == "blocked_invalid_plan":
        bucket = "setup_not_available"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = "setup_not_available"
        row["setup_score_source"] = "fallback"
    elif row.get("liquidity_status") == "passed" and not row.get("setup_plan_available"):
        bucket = "setup_not_available"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = "setup_not_available"
        row["setup_score_source"] = _setup_score_source(row)
    else:
        bucket = "analysis_only_event_risk"
        row["eligible_for_news_check"] = True
        row["eligible_for_setup_engine"] = True
        row["eligible_for_email_main_cards"] = False
        row["setup_plan_status"] = _setup_plan_status(row)
        row["setup_score_source"] = _setup_score_source(row)
        row["news_check_status"] = row.get("news_check_status") or ("checked" if row.get("latest_news_checked") else "pending")
    row["bucket"] = bucket
    row["machine_action"] = action
    row["user_facing_action"] = USER_ACTION_LABELS.get(bucket, action.replace("_", " ").capitalize())
    if bucket == "eligible_setup" and row.get("event_risk_action"):
        row["user_facing_action"] = str(row.get("event_risk_action"))
    row["final_action_display"] = row["user_facing_action"]
    row["eligible_for_sandbox"] = bool(row.get("sandbox_news_gate_passed") and row.get("ready_to_enter") and bucket == "eligible_setup")
    row["eligible_for_production_live"] = False
    row["source_confidence"] = _candidate_source_confidence(row)
    if row.get("ideal_entry_low") and row.get("ideal_entry_high") and not row.get("entry_zone"):
        row["entry_zone"] = f"${float(row['ideal_entry_low']):.2f} - ${float(row['ideal_entry_high']):.2f}"
    if row.get("invalidation_level") and not row.get("invalidation"):
        row["invalidation"] = row.get("invalidation_level")
    if not row.get("next_check"):
        row["next_check"] = "Post-event quote/news refresh before any action."


def _setup_plan_status(row: dict[str, Any]) -> str:
    status = str(row.get("setup_engine_status") or "")
    if status == "full":
        return "generated"
    if status in {"partial", "unavailable"}:
        return "setup_not_available"
    if row.get("eligible_for_setup_engine") is False:
        return "not_evaluated_early_block"
    return "analysis score only"


def _setup_score_source(row: dict[str, Any]) -> str:
    if row.get("setup_engine_status") == "full":
        return "full setup engine"
    if row.get("eligible_for_setup_engine") is False:
        return "not evaluated"
    return "fallback"


def _candidate_source_confidence(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "calendar": {"provider": row.get("source"), "confidence": row.get("source_confidence")},
        "quote": {"provider": row.get("quote_provider"), "status": row.get("quote_freshness_status") or row.get("quote_status")},
        "news": {"status": row.get("news_check_status"), "provider": row.get("news_provider_used") or row.get("news_provider")},
        "ohlcv": {
            "provider": row.get("ohlcv_provider"),
            "status": row.get("ohlcv_freshness_status"),
            "last_bar_date": row.get("ohlcv_last_bar_date"),
        },
        "technical": {"status": row.get("technical_refresh_status"), "source": row.get("technical_source")},
        "setup": {"status": row.get("setup_plan_status"), "source": row.get("setup_plan_source") or row.get("setup_score_source")},
    }


def _normalize_severe_negative_evidence(row: dict[str, Any]) -> None:
    if str(row.get("catalyst_risk_label") or "").lower() != "severe negative catalyst":
        return
    headline = row.get("latest_material_headline") or ""
    source = ""
    top = row.get("top_headlines") if isinstance(row.get("top_headlines"), list) else []
    if top and isinstance(top[0], dict):
        headline = headline or str(top[0].get("headline") or top[0].get("title") or "")
        source = str(top[0].get("source") or "")
    if headline and source:
        row["severe_negative_evidence"] = {"headline": headline, "source": source, "provider": row.get("news_provider_used"), "published_at": (top[0].get("published_at") if top and isinstance(top[0], dict) else "")}
        row["bucket"] = "blocked_news_severe_negative"
        row["final_action"] = "blocked_news_severe_negative"
        row["machine_action"] = "blocked_news_severe_negative"
        row["user_facing_action"] = USER_ACTION_LABELS["blocked_news_severe_negative"]
        row["final_action_display"] = USER_ACTION_LABELS["blocked_news_severe_negative"]
        row["eligible_for_email_main_cards"] = False
        row["eligible_for_sandbox"] = False
        return
    row["catalyst_risk_label"] = "News classification incomplete - manual review required"
    row["news_gate_status"] = "warning"
    row["news_gate_reason"] = "severe negative classification lacked headline/source evidence"
    row["severe_negative_count"] = 0
    row["manual_review_required"] = True
    row["final_action_display"] = row.get("user_facing_action") or "Analysis only - earnings event risk active"


def build_earnings_summary_counts(*, events: list[EarningsEvent], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    buckets = [str(row.get("bucket") or "") for row in candidates]
    return {
        "events_found": len(events),
        "candidates_considered": len(candidates),
        "quote_checked": sum(1 for row in candidates if row.get("quote_status") != "unknown"),
        "liquidity_passed": sum(1 for row in candidates if row.get("liquidity_status") == "passed"),
        "eligible_setup_plans": sum(1 for row in candidates if row.get("setup_plan_available") or row.get("bucket") == "eligible_setup"),
        "analysis_only_event_risk": buckets.count("analysis_only_event_risk"),
        "event_risk_blocked": buckets.count("blocked_hold_through_event"),
        "low_liquidity_blocked": buckets.count("blocked_low_liquidity"),
        "low_price_blocked": buckets.count("blocked_low_price"),
        "missing_quote_blocked": buckets.count("blocked_missing_quote"),
        "news_checked": sum(1 for row in candidates if row.get("latest_news_checked")),
        "news_skipped_early_block": sum(1 for row in candidates if row.get("news_check_status") == "not_checked_early_block"),
        "full_setup_plans_generated": sum(1 for row in candidates if row.get("setup_engine_status") == "full"),
        "setup_not_available_count": sum(1 for row in candidates if row.get("bucket") == "setup_not_available"),
        "fallback_analysis_count": sum(1 for row in candidates if row.get("setup_score_source") == "fallback"),
        "not_evaluated_count": sum(1 for row in candidates if row.get("eligible_for_setup_engine") is False),
        "sandbox_eligible": sum(1 for row in candidates if row.get("eligible_for_sandbox")),
        "production_live_orders_placed": 0,
    }


def _setup_score(row: dict[str, Any]) -> int:
    score = 55
    if row.get("current_price"):
        score += 10
    if row.get("dollar_volume"):
        score += 10
    if row.get("report_time") in {"premarket", "afterhours"}:
        score += 5
    if row.get("eps_estimate") is not None:
        score += 5
    return min(score, 90)


def _risk_score(row: dict[str, Any]) -> int:
    base = 70 if row.get("report_time") in {"premarket", "afterhours"} else 85
    return base


def _action_rank(action: Any) -> int:
    order = {
        "sandbox_place_eligible": 0,
        "sandbox_preview_eligible": 1,
        "setup_review": 2,
        "analysis_only": 3,
        "blocked_hold_through_event": 4,
        "blocked_news_severe_negative": 5,
        "blocked_invalid_plan": 6,
        "blocked_missing_quote": 7,
        "blocked_wide_spread": 8,
        "blocked_low_liquidity": 9,
        "blocked_low_price": 10,
    }
    return order.get(str(action), 9)


def _atr(history: list[dict[str, Any]]) -> float | None:
    if not history:
        return None
    ranges = []
    for row in history[-14:]:
        high = _number(row.get("high"))
        low = _number(row.get("low"))
        close = _number(row.get("close") or row.get("adjusted_close"))
        if high and low:
            ranges.append(high - low)
        elif close:
            ranges.append(close * 0.02)
    return sum(ranges) / len(ranges) if ranges else None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _money(value: Any) -> str:
    number = _number(value)
    return "" if number is None else f"${number:,.2f}"


def _fmp_budget_config(provider_config: dict[str, Any] | None, max_fmp_calls: int | None) -> dict[str, Any]:
    cfg = dict(provider_config or {})
    cfg.setdefault("fmp_budget", {})
    cfg["fmp_budget"].update({"enabled": True, "max_live_calls_per_run": int(max_fmp_calls or 0)})
    return cfg


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def asdict_safe(obj: Any) -> dict[str, Any]:
    return asdict(obj) if hasattr(obj, "__dataclass_fields__") else dict(obj)
