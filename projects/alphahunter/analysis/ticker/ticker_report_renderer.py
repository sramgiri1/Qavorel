"""Orchestrate and render single ticker analysis."""

from __future__ import annotations

import html
import json
import base64
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.nightly.sentiment.sector_mapping import sector_etf_for
from projects.alphahunter.analysis.semantics import attach_decision_semantics
from projects.alphahunter.analysis.semantics.precision_policy import display_price

from .ticker_analysis_quality import write_quality_outputs
from .ticker_analysis_types import TickerAnalysisRequest
from .ticker_chart_pack import generate_chart_pack
from .ticker_data_loader import load_history_for_symbol, load_ticker_data
from .ticker_email_integration import write_and_maybe_send_email
from .ticker_fibonacci import compute_fibonacci
from .ticker_fundamentals import grade_fundamentals
from .ticker_momentum_analysis import analyze_momentum
from .ticker_news_integration import summarize_news
from .ticker_news_level_extractor import extract_external_levels
from .ticker_relative_strength import compute_relative_strength
from .ticker_sentiment_integration import attach_ticker_sentiment
from .ticker_setup_plan import build_setup_plan
from .ticker_tearsheet import generate_ticker_tearsheet
from .ticker_technical_analysis import compute_technical_indicators
from .ticker_valuation_sanitizer import display_metric
from .ticker_validation import apply_validation_to_payload, build_ticker_validation_status, write_validation_outputs
from .ticker_verdict import build_grades, build_verdict
from .ticker_volume_analysis import analyze_volume


def run_ticker_analysis(request: TickerAnalysisRequest, *, automation_config: dict[str, Any] | None = None, dry_run_email: bool = False) -> dict[str, Any]:
    config = dict(automation_config or {})
    generated_at = _now()
    bundle = load_ticker_data(request)
    symbol = bundle.resolution.resolved_symbol or _safe_symbol(request.input_text)
    output_dir = Path("projects/alphahunter/output/analysis/ticker") / symbol
    output_dir.mkdir(parents=True, exist_ok=True)
    technical = compute_technical_indicators(bundle.ohlcv)
    volume = analyze_volume(bundle.ohlcv, technical)
    momentum = analyze_momentum(technical)
    sector_etf = sector_etf_for(bundle.resolution.sector)
    spy_rows = load_history_for_symbol("SPY", period=request.period, interval=request.interval) if bundle.ohlcv else []
    sector_rows = load_history_for_symbol(sector_etf, period=request.period, interval=request.interval) if bundle.ohlcv and sector_etf else []
    relative_strength = compute_relative_strength(bundle.ohlcv, spy_rows, sector_rows, sector_etf=sector_etf)
    fibonacci = compute_fibonacci(bundle.ohlcv, current_price=bundle.quote.get("current_price"))
    news = summarize_news(bundle.news)
    external_levels = extract_external_levels(bundle.news)
    setup_plan = build_setup_plan(technical, volume, relative_strength)
    if external_levels:
        setup_plan["external_levels"] = external_levels
        setup_plan.setdefault("warnings", []).append("External technical levels found in news; compare with Qavorel setup before execution.")
    sentiment_row = {
        "ticker": symbol,
        "company_name": bundle.resolution.company_name,
        "sector_name": bundle.resolution.sector,
        "sector": bundle.resolution.sector,
    }
    sentiment_config = {
        **config,
        "_provider_mode": request.provider_mode,
        "_market_sentiment": True,
        "_sector_sentiment": True,
        "_sentiment_provider": request.provider,
        "_sentiment_risk_mode": "normal",
    }
    try:
        sentiment = attach_ticker_sentiment(sentiment_row, run_id=request.run_id, config=sentiment_config)
    except Exception as exc:
        sentiment = {
            "evidence": {
                "ticker": symbol,
                "sentiment_gate_status": "unavailable",
                "sentiment_gate_reason": f"sentiment unavailable: {type(exc).__name__}",
                "sentiment_check_attempted": True,
            },
            "market_sentiment": {"market_regime_label": "Unknown", "warnings": [str(exc)]},
            "sector_sentiment": {"sector_regime_label": "Unknown", "sector_etf": sector_etf, "warnings": [str(exc)]},
            "output_paths": {},
        }
    fundamentals_grade = grade_fundamentals(bundle.fundamentals)
    charts = generate_chart_pack(
        ticker=symbol,
        output_dir=output_dir,
        rows=bundle.ohlcv,
        technical=technical,
        fibonacci=fibonacci,
        relative_strength=relative_strength,
        spy_rows=spy_rows,
        sector_rows=sector_rows,
        sector_etf=sector_etf,
        source_label=f"{bundle.ohlcv_summary.get('provider', 'unknown')} {request.period} {request.interval}",
        enabled=request.include_charts,
    )
    source_confidence = _source_confidence(bundle, news, sentiment, charts)
    safety_status = _safety_status()
    payload: dict[str, Any] = {
        **brand_metadata(),
        "schema_version": "M28A.v1",
        "run_id": request.run_id,
        "generated_at": generated_at,
        "input": request.input_text,
        "request": request.to_dict(),
        "ticker_resolution": bundle.resolution.to_dict(),
        "quote": bundle.quote,
        "ohlcv_summary": bundle.ohlcv_summary,
        "technical_indicators": technical,
        "fibonacci": fibonacci,
        "volume_analysis": volume,
        "momentum_analysis": momentum,
        "relative_strength": relative_strength,
        "setup_plan": setup_plan,
        "fundamentals": bundle.fundamentals,
        "fundamental_grade": fundamentals_grade,
        "analyst_forecasts": bundle.analyst_forecasts,
        "ownership_profile": bundle.ownership_profile,
        "peer_comparison": bundle.peer_comparison,
        "market_sentiment": sentiment.get("market_sentiment", {}),
        "sector_sentiment": sentiment.get("sector_sentiment", {}),
        "sentiment_evidence": sentiment.get("evidence", {}),
        "news_catalyst": news,
        "external_technical_levels": external_levels,
        "earnings_event": bundle.earnings_event,
        "charts": charts,
        "source_confidence": source_confidence,
        "safety_status": safety_status,
        "warnings": bundle.warnings + bundle.resolution.warnings + charts.get("warnings", []),
        "errors": bundle.errors + bundle.resolution.errors,
        "broker_preview_called": False,
        "broker_place_called": False,
        "sandbox_orders_placed": 0,
        "production_orders_placed": 0,
        "live_orders_placed": 0,
        "_ohlcv_rows": bundle.ohlcv,
    }
    validation_status = build_ticker_validation_status(payload)
    apply_validation_to_payload(payload, validation_status)
    payload["qavorel_grades"] = build_grades(
        technical=technical,
        momentum=momentum,
        volume=volume,
        relative_strength=relative_strength,
        sentiment=payload["sentiment_evidence"],
        news=news,
        setup_plan=setup_plan,
        fundamental_grade=fundamentals_grade,
    )
    payload["qavorel_score_stack"] = _build_score_stack(payload)
    payload["verdict"] = build_verdict(payload)
    semantics_paths = {}
    semantics = attach_decision_semantics(
        payload,
        source_workflow="ticker-analysis",
        primary_timeframe="swing",
        broker_requested=False,
        config=config,
        write_outputs=False,
    )
    payload["verdict"].update(
        {
            "trend_view": semantics.get("trend_view"),
            "setup_action": semantics.get("trade_action"),
            "execution_readiness": semantics.get("execution_readiness"),
            "reason_summary": semantics.get("reason_summary"),
            "bullish_case": semantics.get("bullish_case") or payload["verdict"].get("bullish_case", []),
            "bearish_case": semantics.get("bearish_case") or payload["verdict"].get("bearish_case", []),
            "what_would_change_view": semantics.get("what_would_change_view") or payload["verdict"].get("what_would_change_view", []),
        }
    )
    apply_validation_to_payload(payload, validation_status)
    payload["execution_readiness_detail"] = _execution_readiness_detail(payload)
    from projects.alphahunter.analysis.semantics.semantics_integration import write_semantics_outputs

    semantics_paths = write_semantics_outputs(payload["decision_semantics"])
    payload["tearsheet"] = generate_ticker_tearsheet(payload, output_dir) if request.include_charts else {"enabled": False, "warnings": ["chart generation disabled"]}
    payload.pop("_ohlcv_rows", None)
    validation_paths = write_validation_outputs(payload, output_dir)
    paths = _write_outputs(payload, output_dir)
    paths.update(validation_paths)
    paths.update(semantics_paths)
    payload["output_paths"] = paths
    email_result = write_and_maybe_send_email(
        payload,
        output_dir=output_dir,
        config=config,
        send=request.send_email,
        dry_run=dry_run_email,
        request=request,
    )
    payload["email_result"] = email_result
    paths["email_html"] = email_result.get("html_path")
    if email_result.get("attachment_manifest_json"):
        paths["attachment_manifest_json"] = email_result.get("attachment_manifest_json")
    if email_result.get("attachment_manifest_html"):
        paths["attachment_manifest_html"] = email_result.get("attachment_manifest_html")
    quality_paths = write_quality_outputs(payload, output_dir)
    payload["output_paths"].update(quality_paths)
    _rewrite_json(payload, output_dir)
    return payload


def _write_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    json_path = output_dir / "latest_ticker_analysis.json"
    html_path = output_dir / "latest_ticker_analysis.html"
    md_path = output_dir / "latest_ticker_analysis.md"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_ticker_analysis_html(payload), encoding="utf-8")
    md_path.write_text(render_ticker_analysis_markdown(payload), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path), "markdown": str(md_path)}


def _rewrite_json(payload: dict[str, Any], output_dir: Path) -> None:
    (output_dir / "latest_ticker_analysis.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def render_ticker_analysis_html(payload: dict[str, Any]) -> str:
    symbol = payload.get("ticker_resolution", {}).get("resolved_symbol") or payload.get("input")
    resolution = payload.get("ticker_resolution", {}) if isinstance(payload.get("ticker_resolution"), dict) else {}
    quote = payload.get("quote", {})
    setup = payload.get("setup_plan", {})
    verdict = payload.get("verdict", {})
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    precision = semantics.get("precision_policy", {}) if isinstance(semantics.get("precision_policy"), dict) else {}
    score_stack = payload.get("qavorel_score_stack", {}) if isinstance(payload.get("qavorel_score_stack"), dict) else _build_score_stack(payload)
    charts = payload.get("charts", {}).get("charts", []) if isinstance(payload.get("charts"), dict) else []
    chart_html = "".join(_chart_img(chart) for chart in charts)
    tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
    tearsheet_html = _tearsheet_img(tearsheet)
    company = resolution.get("company_name") or symbol
    exchange = resolution.get("exchange") or "Exchange unavailable"
    sector = resolution.get("sector") or "Sector unavailable"
    industry = resolution.get("industry") or "Industry unavailable"
    nav = [
        ("overview", "Overview"),
        ("validation", "Validation Status"),
        ("verdict", "Qavorel Verdict"),
        ("charts", "Chart & Technicals"),
        ("setup", "Setup Plan"),
        ("analyst", "Analyst Forecasts"),
        ("financials", "Financials / Valuation"),
        ("news", "News & Catalysts"),
        ("earnings", "Earnings / Event Risk"),
        ("sentiment", "Market & Sector Sentiment"),
        ("ownership", "Ownership / Insider / Institutional"),
        ("bulls-bears", "Bulls vs Bears"),
        ("peers", "Peer Comparison"),
        ("execution", "Execution Readiness"),
        ("sources", "Source Confidence"),
    ]
    nav_html = "".join(f"<a href='#{key}'>{html.escape(label)}</a>" for key, label in nav)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{PRODUCT_BRAND} Ticker Analysis - {html.escape(str(symbol))}</title>
<link rel="icon" href="{favicon_data_uri()}">
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#eef2f7;color:#172033;font-family:Inter,Arial,Helvetica,sans-serif;}}
main{{max-width:1240px;margin:0 auto;padding:24px 18px 44px;}}
.hero{{background:linear-gradient(135deg,#0f172a,#1f3766);color:#f8fafc;border-radius:14px;padding:22px;margin-bottom:14px;box-shadow:0 12px 30px rgba(15,23,42,.16)}}
.heroTop{{display:flex;gap:18px;align-items:center;justify-content:space-between;flex-wrap:wrap}} .brand img{{max-width:280px;height:auto}}
h1{{margin:8px 0 4px;font-size:34px;line-height:1.1}} h2{{font-size:20px;margin:0 0 12px}} h3{{font-size:15px;margin:16px 0 8px;color:#23304a}}
.sub{{color:#cbd5e1;line-height:1.45}} .meta{{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}}
.badge{{display:inline-flex;align-items:center;border-radius:999px;padding:5px 9px;background:#e8eef8;color:#24324d;font-size:12px;font-weight:700}} .hero .badge{{background:rgba(255,255,255,.13);color:#f8fafc;border:1px solid rgba(255,255,255,.18)}}
.badge.good{{background:#dcfce7;color:#166534}} .badge.warn{{background:#fef3c7;color:#92400e}} .badge.bad{{background:#fee2e2;color:#991b1b}} .badge.muted{{background:#e5e7eb;color:#475569}}
.nav{{position:sticky;top:0;z-index:2;display:flex;gap:8px;overflow:auto;background:#eef2f7;padding:8px 0 12px;margin-bottom:4px}} .nav a{{white-space:nowrap;text-decoration:none;color:#26344f;background:#fff;border:1px solid #dbe3ef;border-radius:999px;padding:8px 11px;font-size:12px;font-weight:700}}
.panel{{background:#fff;border:1px solid #dfe7f2;border-radius:12px;padding:18px;margin:0 0 14px;box-shadow:0 1px 3px rgba(15,23,42,.05)}} .panelHeader{{display:flex;justify-content:space-between;gap:10px;align-items:start;border-bottom:1px solid #edf1f7;margin:-2px 0 14px;padding-bottom:10px}}
.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}} .grid.two{{grid-template-columns:repeat(2,minmax(0,1fr))}} .grid.three{{grid-template-columns:repeat(3,minmax(0,1fr))}}
.card{{background:#f8fafc;border:1px solid #e5edf7;border-radius:10px;padding:12px;min-height:76px}} .label{{color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:800}} .value{{display:block;margin-top:5px;font-size:18px;font-weight:800;color:#111827;line-height:1.22}} .note{{color:#64748b;font-size:12px;line-height:1.45;margin-top:4px}}
.scoreRow{{display:grid;grid-template-columns:220px 1fr 58px;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid #edf1f7}} .bar{{height:10px;background:#e2e8f0;border-radius:999px;overflow:hidden}} .bar span{{display:block;height:100%;background:linear-gradient(90deg,#3b82f6,#22c55e);border-radius:999px}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border-bottom:1px solid #e5e7eb;padding:9px 8px;text-align:left;vertical-align:top}} th{{color:#475569;font-size:11px;text-transform:uppercase;letter-spacing:.05em}} td .note{{margin-top:2px}}
.charts{{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}} .chart img{{width:100%;height:auto;border:1px solid #dfe7f2;border-radius:10px;background:#fff}} .small{{color:#64748b;font-size:12px;line-height:1.45}}
.split{{display:grid;grid-template-columns:1fr 1fr;gap:12px}} ul.clean{{margin:0;padding-left:18px}} ul.clean li{{margin:6px 0;line-height:1.45}}
.callout{{background:#f8fafc;border-left:4px solid #3b82f6;border-radius:8px;padding:12px;color:#26344f;line-height:1.45}}
@media(max-width:900px){{.grid,.grid.two,.grid.three,.split,.charts{{grid-template-columns:1fr}}.scoreRow{{grid-template-columns:1fr}}h1{{font-size:28px}}}}
</style></head><body><main>
<section class="hero">
  <div class="heroTop"><div class="brand">{data_uri_img_tag("horizontal_logo", width=320)}</div><div class="small">Generated {html.escape(str(payload.get("generated_at")))}</div></div>
  <h1>{html.escape(str(symbol))} — {html.escape(str(company))}</h1>
  <div class="sub">{html.escape(str(exchange))} · {html.escape(str(industry))} · {html.escape(str(sector))}</div>
  <div class="meta">
    {_badge("Trend View", semantics.get("trend_view") or verdict.get("overall_label"))}
    {_badge("Validation", (payload.get("ticker_validation_status") or {}).get("validation_status"))}
    {_badge("Trade Action", semantics.get("trade_action") or verdict.get("setup_action"))}
    {_badge("Execution Readiness", semantics.get("execution_readiness") or verdict.get("execution_readiness"), "warn")}
    {_badge("News Gate", _news_label(payload.get("news_catalyst", {})))}
    {_badge("Market", payload.get("market_sentiment", {}).get("market_regime_label"))}
    {_badge("Sector", payload.get("sector_sentiment", {}).get("sector_regime_label"))}
    {_badge("Safety", "Research only")}
  </div>
</section>
<nav class="nav">{nav_html}</nav>
{_research_section("overview", "Overview", _overview_html(payload, precision))}
{_research_section("validation", "Validation Status", _validation_status_html(payload))}
{_research_section("verdict", "Qavorel Verdict", _verdict_research_html(payload))}
{_research_section("charts", "Chart & Technicals", f"{tearsheet_html}<div class='charts'>{chart_html}</div>{_technical_summary_html(payload)}")}
{_research_section("setup", "Setup Plan", _setup_research_html(payload))}
{_research_section("analyst", "Analyst Forecasts", _analyst_html(payload))}
{_research_section("financials", "Financials / Valuation", _financials_html(payload))}
{_research_section("news", "News & Catalysts", _news_research_html(payload.get("news_catalyst", {})))}
{_research_section("earnings", "Earnings / Event Risk", _earnings_html(payload))}
{_research_section("sentiment", "Market & Sector Sentiment", _sentiment_html(payload))}
{_research_section("ownership", "Ownership / Insider / Institutional", _ownership_html(payload))}
{_research_section("bulls-bears", "Bulls vs Bears", _bulls_bears_html(payload))}
{_research_section("peers", "Peer Comparison", _peers_html(payload))}
{_research_section("execution", "Execution Readiness", _execution_html(payload))}
{_research_section("sources", "Source Confidence", _source_confidence_html(payload))}
{_research_section("methodology", "Methodology", "<p>Qavorel combines current quote context, OHLCV-derived technicals, setup geometry, news/catalyst checks, sentiment regime, financial context, and execution-readiness gates. Analyst targets are external context and are not used as Qavorel target 1 or target 2.</p>")}
<p class="small">Disclaimer: Qavorel outputs are research workflow support only and are not investment advice. Manual review is required before any trading decision.</p>
</main></body></html>"""


def render_ticker_analysis_markdown(payload: dict[str, Any]) -> str:
    symbol = payload.get("ticker_resolution", {}).get("resolved_symbol") or payload.get("input")
    setup = payload.get("setup_plan", {})
    verdict = payload.get("verdict", {})
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    return "\n".join(
        [
            f"# {PRODUCT_BRAND} Ticker Analysis - {symbol}",
            "",
            f"Generated: {payload.get('generated_at')}",
            f"Overall: {verdict.get('overall_label')}",
            f"Validation: {validation.get('validation_status')}",
            f"First failed rule: {validation.get('first_failed_rule') or 'None'}",
            f"Current: {payload.get('quote', {}).get('current_price')}",
            f"Setup: {setup.get('readiness_status')}",
            f"Entry: {setup.get('ideal_entry_low')} - {setup.get('ideal_entry_high')}",
            f"Targets: {setup.get('target_1')} / {setup.get('target_2')}",
            f"Invalidation: {setup.get('invalidation_level')}",
            f"R/R: {setup.get('reward_risk_from_current')}",
            "",
            "Research only. No broker preview or place call was made.",
        ]
    ) + "\n"


def _source_confidence(bundle: Any, news: dict[str, Any], sentiment: dict[str, Any], charts: dict[str, Any]) -> dict[str, Any]:
    return {
        "quote": {"provider": bundle.quote.get("quote_provider"), "freshness": bundle.quote.get("quote_freshness"), "timestamp": bundle.quote.get("quote_timestamp")},
        "ohlcv": {"provider": bundle.ohlcv_summary.get("provider"), "last_bar_date": bundle.ohlcv_summary.get("last_bar_date"), "bar_count": bundle.ohlcv_summary.get("bar_count"), "adjustment_status": bundle.ohlcv_summary.get("adjustment_status")},
        "news": {"provider": news.get("provider"), "status": news.get("status"), "gate_impact": news.get("news_gate_status")},
        "fundamentals": {"provider": bundle.fundamentals.get("provider"), "status": bundle.fundamentals.get("status")},
        "analyst_forecasts": {"provider": bundle.analyst_forecasts.get("provider"), "status": bundle.analyst_forecasts.get("status"), "freshness": bundle.analyst_forecasts.get("freshness")},
        "ownership": {"provider": bundle.ownership_profile.get("provider"), "status": bundle.ownership_profile.get("status"), "freshness": bundle.ownership_profile.get("freshness")},
        "peers": {"provider": bundle.peer_comparison.get("provider"), "status": bundle.peer_comparison.get("status"), "freshness": bundle.peer_comparison.get("freshness")},
        "market_sector": {"provider": sentiment.get("market_sentiment", {}).get("quote_provider"), "market_freshness": sentiment.get("market_sentiment", {}).get("data_freshness"), "sector_freshness": sentiment.get("sector_sentiment", {}).get("data_freshness")},
        "charts": {"generated": bool(charts.get("charts")), "source_label": (charts.get("charts") or [{}])[0].get("source_label") if charts.get("charts") else None},
    }


def _safety_status() -> dict[str, Any]:
    return {
        "research_only": True,
        "sandbox_orders_placed": 0,
        "production_preview_requested": False,
        "production_live_orders_placed": 0,
        "broker_actions": "none",
        "manual_review_required": True,
        "note": "This report does not place orders. Use sandbox-preview or sandbox-5 separately for execution validation.",
    }


def _build_score_stack(payload: dict[str, Any]) -> dict[str, Any]:
    grades = payload.get("qavorel_grades", {}) if isinstance(payload.get("qavorel_grades"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    analyst = payload.get("analyst_forecasts", {}) if isinstance(payload.get("analyst_forecasts"), dict) else {}
    fundamental = payload.get("fundamental_grade", {}) if isinstance(payload.get("fundamental_grade"), dict) else {}
    news = payload.get("news_catalyst", {}) if isinstance(payload.get("news_catalyst"), dict) else {}
    sentiment = payload.get("sentiment_evidence", {}) if isinstance(payload.get("sentiment_evidence"), dict) else {}
    missing: list[str] = []
    warnings: list[str] = []
    technical_score = _grade_score(grades.get("Technical Grade"), missing, "technical")
    momentum_score = _grade_score(grades.get("Momentum Grade"), missing, "momentum")
    volume_score = _grade_score(grades.get("Volume Grade"), missing, "volume")
    relative_score = _grade_score(grades.get("Relative Strength Grade"), missing, "relative strength")
    analyst_score = _analyst_alignment_score(analyst, missing)
    fundamental_score = _grade_score(fundamental.get("composite_fundamental_grade") or grades.get("Fundamental Snapshot Grade"), missing, "fundamentals")
    valuation_score = _grade_score(fundamental.get("valuation_grade") or grades.get("Valuation Grade"), missing, "valuation")
    news_score = _news_score(news, missing)
    sentiment_score = _sentiment_alignment_score(sentiment, missing)
    execution_score = _execution_score(setup)
    scored = [
        technical_score,
        momentum_score,
        volume_score,
        relative_score,
        analyst_score,
        fundamental_score,
        valuation_score,
        news_score,
        sentiment_score,
        execution_score,
    ]
    available = [item for item in scored if item is not None]
    composite = round(sum(available) / len(available), 1) if available else None
    if setup.get("plan_status") != "complete":
        warnings.append("Setup plan is unavailable, so execution readiness score is low.")
    if news.get("status") in {"unavailable", "disabled"}:
        warnings.append("News/catalyst score is limited by unavailable news coverage.")
    return {
        "composite_score": composite,
        "composite_label": _score_label(composite),
        "technical_score": technical_score,
        "momentum_score": momentum_score,
        "volume_score": volume_score,
        "relative_strength_score": relative_score,
        "analyst_alignment_score": analyst_score,
        "fundamental_quality_score": fundamental_score,
        "valuation_risk_score": valuation_score,
        "news_catalyst_score": news_score,
        "market_sector_alignment_score": sentiment_score,
        "execution_readiness_score": execution_score,
        "confidence": _score_confidence(available, missing),
        "missing_inputs": sorted(set(missing)),
        "warnings": sorted(set(warnings + [str(item) for item in payload.get("warnings", []) if item])),
    }


def _execution_readiness_detail(payload: dict[str, Any]) -> dict[str, Any]:
    quote = payload.get("quote", {}) if isinstance(payload.get("quote"), dict) else {}
    ohlcv = payload.get("ohlcv_summary", {}) if isinstance(payload.get("ohlcv_summary"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    news = payload.get("news_catalyst", {}) if isinstance(payload.get("news_catalyst"), dict) else {}
    sentiment = payload.get("sentiment_evidence", {}) if isinstance(payload.get("sentiment_evidence"), dict) else {}
    earnings = payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    blocked_reasons = []
    if validation.get("validation_status") == "failed":
        blocked_reasons.append(f"Ticker validation failed: {validation.get('first_failed_rule_reason') or validation.get('first_failed_rule')}")
    if quote.get("quote_freshness") not in {"fresh", "provider_latest"}:
        blocked_reasons.append("Final quote freshness must be confirmed.")
    if setup.get("plan_status") != "complete":
        blocked_reasons.append("Setup plan is not complete.")
    if news.get("news_gate_status") in {"unavailable", "blocked_severe_negative"}:
        blocked_reasons.append("News/catalyst gate requires manual review.")
    if sentiment.get("sentiment_gate_status") == "blocked":
        blocked_reasons.append("Market/sector sentiment gate is blocked.")
    if str(earnings.get("earnings_risk_label") or "").lower().find("manual") >= 0:
        blocked_reasons.append("Earnings/event risk requires manual review.")
    action = semantics.get("trade_action") or payload.get("verdict", {}).get("setup_action")
    return {
        "execution_readiness": semantics.get("execution_readiness") or payload.get("verdict", {}).get("execution_readiness") or "Research only",
        "first_failed_rule": validation.get("first_failed_rule") or ("none" if not blocked_reasons else "unknown"),
        "first_failed_rule_reason": validation.get("first_failed_rule_reason") or ("none" if not blocked_reasons else blocked_reasons[0]),
        "research_only": True,
        "sandbox_review_possible": bool(setup.get("plan_status") == "complete" and not blocked_reasons),
        "sandbox_blocked_reason": "; ".join(blocked_reasons) if blocked_reasons else "No research-page block; sandbox preview still requires separate execution-fill validation.",
        "production_preview_possible": False,
        "live_locked": True,
        "final_quote_check": quote.get("quote_freshness") or "Unavailable",
        "ohlcv_check": ohlcv.get("freshness_status") or "Unavailable",
        "setup_plan_check": setup.get("plan_status") or "Unavailable",
        "entry_readiness": setup.get("readiness_status") or "Unavailable",
        "reward_risk_check": setup.get("risk_action_impact") or setup.get("reward_risk_from_current") or "Unavailable",
        "news_gate": _news_label(news),
        "sentiment_gate": sentiment.get("sentiment_gate_status") or "Unavailable",
        "earnings_event_gate": earnings.get("earnings_risk_label") or "Unavailable",
        "existing_holding_check": "Not checked in ticker-analysis report",
        "broker_preflight_status": "Not run; ticker analysis does not call broker preview/place",
        "recommended_next_step": _recommended_next_step(action, setup, news),
    }


def _research_section(section_id: str, title: str, body: str) -> str:
    return f"<section id='{html.escape(section_id)}' class='panel'><div class='panelHeader'><h2>{html.escape(title)}</h2></div>{body}</section>"


def _overview_html(payload: dict[str, Any], precision: dict[str, Any]) -> str:
    resolution = payload.get("ticker_resolution", {}) if isinstance(payload.get("ticker_resolution"), dict) else {}
    quote = payload.get("quote", {}) if isinstance(payload.get("quote"), dict) else {}
    fundamentals = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    earnings = payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    score_stack = payload.get("qavorel_score_stack", {}) if isinstance(payload.get("qavorel_score_stack"), dict) else _build_score_stack(payload)
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    cards = [
        _card("Current Price", display_price(quote.get("current_price"), precision, "current_price"), f"{_signed_money(quote.get('day_change'))} / {_signed_pct(quote.get('day_change_percent'))} today"),
        _card("Quote Freshness", quote.get("quote_freshness"), f"{quote.get('quote_provider') or 'provider unavailable'} · {quote.get('quote_timestamp') or 'timestamp unavailable'}"),
        _card("Market Cap", _format_large(fundamentals.get("market_cap") or quote.get("market_cap")), "Provider latest"),
        _card("Beta", _value(fundamentals.get("beta")), "Unavailable when provider omits beta"),
        _card("Next Earnings", earnings.get("next_earnings_date"), earnings.get("report_time") or "report time unavailable"),
        _card("Dividend Yield", _format_pct(fundamentals.get("dividend_yield")), "Unavailable for non-dividend or missing data"),
        _card("Setup Status", setup.get("readiness_status"), setup.get("activation_trigger")),
        _card("Validation Status", validation.get("validation_status"), validation.get("validation_summary")),
        _card("Composite Score", _value(score_stack.get("composite_score")), score_stack.get("composite_label")),
    ]
    return (
        f"<div class='grid'>{''.join(cards)}</div>"
        "<h3>Qavorel Score Stack</h3>"
        f"{_score_stack_html(score_stack)}"
        "<div class='callout'>Ticker analysis is research only. Execution requires a separate sandbox preview through execution-fill validation; this page never places orders.</div>"
    )


def _validation_status_html(payload: dict[str, Any]) -> str:
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    if not validation:
        return "<p class='callout'>Validation status unavailable. Treat this report as manual-review required.</p>"
    status = str(validation.get("validation_status") or "unknown")
    rows = [
        ("Status", status),
        ("Summary", validation.get("validation_summary")),
        ("First Failed Rule", validation.get("first_failed_rule") or "None"),
        ("First Failed Reason", validation.get("first_failed_rule_reason") or "None"),
        ("Manual Review Required", _yes_no(validation.get("manual_review_required"))),
        ("Scanner Impact", "Candidate remains visible; scanner_suppressed=false"),
        ("Execution Impact", "Blocked by validation" if not validation.get("can_feed_execution_fill") else "Can feed execution-fill"),
    ]
    body = _kv_cards(rows, columns="three")
    body += "<h3>Fatal Errors</h3>" + _list(validation.get("fatal_errors", []), css_class="clean")
    body += "<h3>Warnings</h3>" + _list(validation.get("warnings", []), css_class="clean")
    body += "<h3>Missing Inputs</h3>" + _list(validation.get("missing_inputs", []), css_class="clean")
    body += "<h3>R/R Self-Consistency</h3>" + _rr_validation_table(validation)
    return body


def _verdict_research_html(payload: dict[str, Any]) -> str:
    verdict = payload.get("verdict", {}) if isinstance(payload.get("verdict"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    return (
        _kv_cards(
            [
                ("Trend View", semantics.get("trend_view") or verdict.get("trend_view")),
                ("Trade Action", semantics.get("trade_action") or verdict.get("setup_action")),
                ("Execution Readiness", semantics.get("execution_readiness") or verdict.get("execution_readiness")),
                ("Reason", semantics.get("reason_summary") or verdict.get("reason_summary")),
            ]
        )
        + "<div class='split'><div><h3>Bulls Say</h3>"
        + _list(verdict.get("bullish_case", []), css_class="clean")
        + "</div><div><h3>Bears Say</h3>"
        + _list(verdict.get("bearish_case", []), css_class="clean")
        + "</div></div><h3>What Would Change The View</h3>"
        + _list(verdict.get("what_would_change_view", []), css_class="clean")
    )


def _technical_summary_html(payload: dict[str, Any]) -> str:
    tech = payload.get("technical_indicators", {}) if isinstance(payload.get("technical_indicators"), dict) else {}
    volume = payload.get("volume_analysis", {}) if isinstance(payload.get("volume_analysis"), dict) else {}
    momentum = payload.get("momentum_analysis", {}) if isinstance(payload.get("momentum_analysis"), dict) else {}
    fib = payload.get("fibonacci", {}) if isinstance(payload.get("fibonacci"), dict) else {}
    rs = payload.get("relative_strength", {}) if isinstance(payload.get("relative_strength"), dict) else {}
    return (
        "<h3>Technicals Summary</h3>"
        + _kv_cards(
            [
                ("Price vs SMA20", _bool_label(tech.get("price_above_sma20"), "Above", "Below / unavailable")),
                ("Price vs SMA50", _bool_label(tech.get("price_above_sma50"), "Above", "Below / unavailable")),
                ("Price vs SMA200", _bool_label(tech.get("price_above_sma200"), "Above", "Below / unavailable")),
                ("SMA Trend", _bool_label(tech.get("sma50_above_sma200"), "50D above 200D", "Not confirmed")),
                ("RSI", _value(tech.get("rsi_14"))),
                ("MACD Histogram", _value(tech.get("macd_histogram"))),
                ("ATR", _value(tech.get("atr_14"))),
                ("Relative Volume", _value(volume.get("relative_volume"))),
                ("Volume Confirmation", volume.get("volume_confirmation_label")),
                ("Momentum", momentum.get("momentum_label")),
                ("Fibonacci Context", fib.get("context") or fib.get("nearest_level_label")),
                ("Relative Strength", rs.get("relative_strength_label")),
            ],
            columns="three",
        )
    )


def _setup_research_html(payload: dict[str, Any]) -> str:
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    precision = semantics.get("precision_policy", {}) if isinstance(semantics.get("precision_policy"), dict) else {}
    rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
    stops = semantics.get("stop_framework", {}) if isinstance(semantics.get("stop_framework"), dict) else {}
    return _kv_cards(
        [
            ("Setup Type", setup.get("setup_type")),
            ("Setup Status", setup.get("readiness_status")),
            ("Plan Source", setup.get("plan_source")),
            ("Current Price", display_price(setup.get("current_price"), precision, "current_price")),
            ("Entry Zone", _entry(setup, precision)),
            ("Breakout Trigger", display_price(setup.get("breakout_trigger"), precision, "breakout_trigger")),
            ("Pullback Zone", setup.get("pullback_zone")),
            ("Target 1", display_price(setup.get("target_1"), precision, "target_1")),
            ("Target 2", display_price(setup.get("target_2"), precision, "target_2")),
            ("Tactical Stop", display_price((stops.get("tactical_stop") or {}).get("level") or setup.get("tactical_invalidation"), precision, "tactical_invalidation")),
            ("Swing Invalidation", display_price((stops.get("swing_invalidation") or {}).get("level"), precision, "swing_invalidation")),
            ("Structural Invalidation", display_price((stops.get("structural_invalidation") or {}).get("level") or setup.get("structural_invalidation") or setup.get("invalidation_level"), precision, "structural_invalidation")),
            ("R/R From Entry", setup.get("reward_risk_from_entry")),
            ("R/R From Current", setup.get("reward_risk_from_current")),
            ("R/R Basis", rr.get("displayed_rr_basis")),
            ("Active Setup Variant", setup.get("active_setup_variant")),
            ("Active Entry Basis", setup.get("active_entry_basis")),
            ("Setup Variant Action", setup.get("setup_variant_action")),
            ("Time Horizon", setup.get("time_horizon")),
            ("Activation Trigger", setup.get("activation_trigger")),
            ("Volume Confirmation", setup.get("volume_confirmation_label")),
            ("Relative Strength", setup.get("relative_strength_label")),
            ("What Improves Setup", "Pullback into entry zone, stronger R/R, volume confirmation, or fresh catalyst support."),
            ("What Invalidates Setup", setup.get("risk_action_impact") or setup.get("stop_realism_label")),
        ],
        columns="three",
    ) + _external_levels_html(payload) + _setup_rr_table(setup)


def _analyst_html(payload: dict[str, Any]) -> str:
    analyst = payload.get("analyst_forecasts", {}) if isinstance(payload.get("analyst_forecasts"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    rows = [
        ("Rating Consensus", analyst.get("rating_consensus")),
        ("Average Price Target", _format_money(analyst.get("average_price_target"))),
        ("High Price Target", _format_money(analyst.get("high_price_target"))),
        ("Low Price Target", _format_money(analyst.get("low_price_target"))),
        ("Upside/Downside To Average", _signed_pct(analyst.get("upside_downside_to_average_pct"))),
        ("Number Of Analysts", analyst.get("number_of_analysts")),
        ("Recent Target Changes", analyst.get("recent_target_changes")),
        ("Recent Upgrades/Downgrades", analyst.get("recent_upgrades_downgrades")),
        ("EPS Forecast", analyst.get("eps_forecast")),
        ("Revenue Forecast", _format_large(analyst.get("revenue_forecast"))),
        ("Provider", analyst.get("provider") or analyst.get("analyst_data_provider")),
        ("Freshness", analyst.get("freshness")),
        ("Qavorel Target 1 vs Consensus", _target_relation(setup.get("target_1"), analyst)),
        ("Qavorel Target 2 vs Consensus", _target_relation(setup.get("target_2"), analyst)),
    ]
    note = "<p class='note'>Analyst targets are external context only. Qavorel target 1 and target 2 remain generated from technical setup geometry unless explicitly configured otherwise.</p>"
    return _kv_cards(rows, columns="three") + note


def _financials_html(payload: dict[str, Any]) -> str:
    f = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    g = payload.get("fundamental_grade", {}) if isinstance(payload.get("fundamental_grade"), dict) else {}
    groups = [
        ("Company Size", [("Market Cap", _format_large(f.get("market_cap"))), ("Enterprise Value", _format_large(f.get("enterprise_value"))), ("Beta", f.get("beta"))]),
        ("Balance Sheet", [("Cash", _format_large(f.get("total_cash"))), ("Debt", _format_large(f.get("total_debt"))), ("Net Cash/Debt", _format_large(f.get("net_cash_debt"))), ("Debt/Equity", display_metric(f, "debt_to_equity"))]),
        ("Profitability", [("Gross Margin", _format_pct(f.get("gross_margin"))), ("Operating Margin", _format_pct(f.get("operating_margin"))), ("Net Margin", _format_pct(f.get("net_margin"))), ("ROE", _format_pct(f.get("return_on_equity"))), ("ROA", _format_pct(f.get("return_on_assets")))]),
        ("Growth", [("Revenue Growth", _format_pct(f.get("revenue_growth"))), ("EPS Growth", _format_pct(f.get("eps_growth"))), ("Forward EPS", f.get("forward_eps")), ("Total Revenue", _format_large(f.get("total_revenue")))]),
        ("Valuation", [("P/E", display_metric(f, "trailing_pe")), ("Forward P/E", display_metric(f, "forward_pe")), ("PEG", display_metric(f, "peg")), ("P/S", f.get("price_to_sales")), ("P/B", f.get("price_to_book")), ("EV/Sales", f.get("enterprise_to_revenue")), (str((f.get("valuation_display_labels") or {}).get("enterprise_to_ebitda") or "EV/EBITDA"), display_metric(f, "enterprise_to_ebitda"))]),
        ("Cash Flow", [("Operating Cash Flow", _format_large(f.get("operating_cash_flow"))), ("Free Cash Flow", _format_large(f.get("free_cash_flow")))]),
        ("Grades", [("Growth Grade", g.get("growth_grade")), ("Gross Margin Grade", g.get("gross_margin_grade")), ("GAAP Profitability Grade", g.get("gaap_profitability_grade")), ("Adjusted Profitability Grade", g.get("adjusted_profitability_grade")), ("Profitability Grade", g.get("profitability_grade")), ("Valuation Grade", g.get("valuation_grade")), ("Balance Sheet Grade", g.get("balance_sheet_grade")), ("Cash Flow Grade", g.get("cash_flow_grade")), ("Composite Fundamental Grade", g.get("composite_fundamental_grade")), ("Profitability Summary", g.get("profitability_summary"))]),
    ]
    return "".join(f"<h3>{html.escape(title)}</h3>{_kv_cards(rows, columns='three')}" for title, rows in groups) + _provider_note(f)


def _news_research_html(news: dict[str, Any]) -> str:
    headlines = news.get("top_headlines") or []
    catalyst = _news_label(news)
    body = _kv_cards(
        [
            ("Catalyst Label", catalyst),
            ("Provider", news.get("provider")),
            ("Latest News Checked", _yes_no(news.get("latest_news_checked"))),
            ("Positive Count", news.get("positive_count")),
            ("Mixed Count", news.get("mixed_count")),
            ("Negative Count", news.get("negative_count")),
            ("Severe Count", news.get("severe_negative_count")),
            ("Catalyst Action", news.get("news_impact_on_view")),
            ("Manual Review Required", _yes_no(news.get("status") in {"unavailable", "disabled"} or news.get("severe_negative_count"))),
        ],
        columns="three",
    )
    if headlines:
        rows = "".join(
            "<tr>"
            f"<td>{html.escape(str(item.get('headline') or 'Unavailable'))}<div class='note'>{html.escape(str(item.get('classifier_reason') or ''))}</div></td>"
            f"<td>{html.escape(str(item.get('source') or 'Unavailable'))}</td>"
            f"<td>{html.escape(str(item.get('published_at') or 'Unavailable'))}</td>"
            f"<td>{html.escape(_human_label(item.get('sentiment_label')))}</td>"
            "</tr>"
            for item in headlines
        )
        body += f"<h3>Latest Headlines</h3><table><thead><tr><th>Headline / Evidence</th><th>Source</th><th>Published</th><th>Label</th></tr></thead><tbody>{rows}</tbody></table>"
    else:
        body += "<p class='callout'>News coverage is unavailable or no material headlines were returned. Treat catalyst state as manual-review required, not clean.</p>"
    return body


def _earnings_html(payload: dict[str, Any]) -> str:
    earnings = payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {}
    event = payload.get("decision_semantics", {}).get("event_reaction", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    return _kv_cards(
        [
            ("Next Earnings Date", earnings.get("next_earnings_date")),
            ("Provider Stale Date", earnings.get("provider_returned_date") if earnings.get("event_data_status") == "stale_provider_date" else None),
            ("Event Data Status", earnings.get("event_data_status")),
            ("Report Time", earnings.get("report_time")),
            ("EPS Estimate", earnings.get("eps_estimate")),
            ("Revenue Estimate", earnings.get("revenue_estimate")),
            ("Last Earnings Date", earnings.get("recent_earnings_date")),
            ("Last EPS Result", earnings.get("last_eps_result")),
            ("Beat/Miss", earnings.get("beat_miss")),
            ("Post-Earnings Reaction", event.get("post_event_risk_label")),
            ("Event Risk Label", earnings.get("earnings_risk_label")),
            ("Event Gate Blocks Execution", _yes_no(earnings.get("event_gate_blocks_execution"))),
            ("No-Hold-Through Impact", "No-hold-through earnings rule remains visible and must be reviewed before any execution workflow."),
            ("Provider", earnings.get("provider")),
        ],
        columns="three",
    )


def _sentiment_html(payload: dict[str, Any]) -> str:
    market = payload.get("market_sentiment", {}) if isinstance(payload.get("market_sentiment"), dict) else {}
    sector = payload.get("sector_sentiment", {}) if isinstance(payload.get("sector_sentiment"), dict) else {}
    evidence = payload.get("sentiment_evidence", {}) if isinstance(payload.get("sentiment_evidence"), dict) else {}
    market_rows = [
        ("Market Regime", market.get("market_regime_label")),
        ("Market Score", _score_value_100(market.get("market_sentiment_score"))),
        ("SPY Status", _sma_status(market, "spy")),
        ("QQQ Status", _sma_status(market, "qqq")),
        ("IWM Status", _sma_status(market, "iwm")),
        ("VIX", market.get("vix_level")),
        ("Breadth Score", _score_value_100(market.get("market_breadth_score"))),
        ("Freshness", market.get("data_freshness")),
    ]
    sector_rows = [
        ("Sector ETF", sector.get("sector_etf")),
        ("Sector Regime", sector.get("sector_regime_label")),
        ("Sector Score", _score_value_100(sector.get("sector_sentiment_score"))),
        ("Sector Return 5D", _signed_pct(sector.get("sector_return_5d"))),
        ("Sector vs SPY 5D", _signed_pct(sector.get("sector_vs_spy_5d"))),
        ("Ticker vs Sector", evidence.get("ticker_vs_sector_relative_strength")),
        ("Gate Status", evidence.get("sentiment_gate_status")),
        ("Candidate Impact", evidence.get("sentiment_gate_reason")),
    ]
    return "<div class='split'><div><h3>Market</h3>" + _kv_cards(market_rows) + "</div><div><h3>Sector</h3>" + _kv_cards(sector_rows) + "</div></div>"


def _ownership_html(payload: dict[str, Any]) -> str:
    ownership = payload.get("ownership_profile", {}) if isinstance(payload.get("ownership_profile"), dict) else {}
    return _kv_cards(
        [
            ("Insider Ownership", _format_pct(ownership.get("insider_ownership_pct"), already_pct=True)),
            ("Institutional Ownership", _format_pct(ownership.get("institutional_ownership_pct"), already_pct=True)),
            ("Mutual Fund Ownership", _format_pct(ownership.get("mutual_fund_ownership_pct"), already_pct=True)),
            ("Public Float", _format_large(ownership.get("public_float"))),
            ("Short Interest", _format_large(ownership.get("short_interest"))),
            ("Short Interest Ratio", ownership.get("short_interest_ratio")),
            ("Recent Insider Buys/Sells", ownership.get("recent_insider_buys_sells")),
            ("Institutional Trend", ownership.get("institutional_trend")),
            ("Hedge Fund Trend", ownership.get("hedge_fund_trend")),
            ("Provider", ownership.get("provider")),
            ("Freshness", ownership.get("freshness")),
        ],
        columns="three",
    ) + _provider_note(ownership)


def _bulls_bears_html(payload: dict[str, Any]) -> str:
    verdict = payload.get("verdict", {}) if isinstance(payload.get("verdict"), dict) else {}
    return (
        "<div class='split'><div><h3>Bulls Say</h3>"
        + _list(verdict.get("bullish_case", []), css_class="clean")
        + "</div><div><h3>Bears Say</h3>"
        + _list(verdict.get("bearish_case", []), css_class="clean")
        + "</div></div>"
    )


def _peers_html(payload: dict[str, Any]) -> str:
    peer = payload.get("peer_comparison", {}) if isinstance(payload.get("peer_comparison"), dict) else {}
    peers = peer.get("peers") or []
    if not peers:
        return _provider_note(peer) + "<p>Peer comparison unavailable for this ticker/industry.</p>"
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('peer_ticker') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('company') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('price_change') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('market_cap') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('valuation') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('revenue_growth') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('profitability') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('technical_trend') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('relative_strength') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('analyst_consensus') or 'Unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('qavorel_score') or 'Unavailable'))}</td>"
        "</tr>"
        for item in peers
    )
    return _provider_note(peer) + f"<table><thead><tr><th>Peer</th><th>Company</th><th>Price Change</th><th>Market Cap</th><th>Valuation</th><th>Revenue Growth</th><th>Profitability</th><th>Technical Trend</th><th>RS</th><th>Analyst</th><th>Qavorel Score</th></tr></thead><tbody>{rows}</tbody></table>"


def _rr_validation_table(validation: dict[str, Any]) -> str:
    rr_validation = validation.get("reward_risk_validation") if isinstance(validation.get("reward_risk_validation"), dict) else {}
    rows = rr_validation.get("setup_variant_rr_table") or []
    if not rows:
        return "<p>Reward/risk validation unavailable.</p>"
    body = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('label') or ''))}</td>"
        f"<td>{html.escape(_format_money(item.get('entry')))}</td>"
        f"<td>{html.escape(_format_money(item.get('target')))}</td>"
        f"<td>{html.escape(_format_money(item.get('stop')))}</td>"
        f"<td>{html.escape(_value(item.get('rr') if item.get('rr') is not None else 'n/m'))}</td>"
        f"<td>{html.escape(str(item.get('basis') or ''))}</td>"
        "</tr>"
        for item in rows[:16]
    )
    return "<table><thead><tr><th>Basis</th><th>Entry</th><th>Target</th><th>Stop</th><th>R/R</th><th>Stop Basis</th></tr></thead><tbody>" + body + "</tbody></table>"


def _setup_rr_table(setup: dict[str, Any]) -> str:
    rows = setup.get("setup_variant_rr_table") if isinstance(setup.get("setup_variant_rr_table"), list) else []
    if not rows:
        return ""
    body = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('label') or ''))}</td>"
        f"<td>{html.escape(_value(item.get('rr') if item.get('rr') is not None else 'n/m'))}</td>"
        f"<td>{html.escape(str(item.get('basis') or ''))}</td>"
        "</tr>"
        for item in rows[:12]
    )
    return "<h3>Setup Variant R/R Table</h3><table><thead><tr><th>Scenario</th><th>R/R</th><th>Stop Basis</th></tr></thead><tbody>" + body + "</tbody></table>"


def _external_levels_html(payload: dict[str, Any]) -> str:
    levels = payload.get("external_technical_levels") if isinstance(payload.get("external_technical_levels"), list) else []
    if not levels:
        return "<h3>External Technical Levels</h3><p class='note'>No external technical levels were extracted from current headlines.</p>"
    body = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('level_type') or ''))}</td>"
        f"<td>{html.escape(_format_money(item.get('price')))}</td>"
        f"<td>{html.escape(str(item.get('source') or ''))}</td>"
        f"<td>{html.escape(str(item.get('headline') or ''))}</td>"
        f"<td>{html.escape('Yes' if item.get('used_in_setup') else 'No - context only')}</td>"
        "</tr>"
        for item in levels
    )
    return (
        "<h3>External Technical Levels</h3>"
        "<p class='note'>External levels are evidence/context, not automatic Qavorel trade levels.</p>"
        "<table><thead><tr><th>Type</th><th>Price</th><th>Source</th><th>Headline</th><th>Used</th></tr></thead><tbody>"
        + body
        + "</tbody></table>"
    )


def _execution_html(payload: dict[str, Any]) -> str:
    detail = payload.get("execution_readiness_detail", {}) if isinstance(payload.get("execution_readiness_detail"), dict) else _execution_readiness_detail(payload)
    rows = [(key.replace("_", " ").title(), value) for key, value in detail.items()]
    command = "python3 -m projects.alphahunter.automation.run_premarket --smart-profile sandbox-preview-5 --selection-mode live-first"
    return _kv_cards(rows, columns="three") + f"<div class='callout'>Recommended route for execution review: <code>{html.escape(command)}</code>. This ticker-analysis page has no order-placement control.</div>"


def _source_confidence_html(payload: dict[str, Any]) -> str:
    source = payload.get("source_confidence", {}) if isinstance(payload.get("source_confidence"), dict) else {}
    analyst = payload.get("analyst_forecasts", {}) if isinstance(payload.get("analyst_forecasts"), dict) else {}
    ownership = payload.get("ownership_profile", {}) if isinstance(payload.get("ownership_profile"), dict) else {}
    peers = payload.get("peer_comparison", {}) if isinstance(payload.get("peer_comparison"), dict) else {}
    groups = {
        "Quote": source.get("quote", {}),
        "OHLCV": source.get("ohlcv", {}),
        "News": source.get("news", {}),
        "Fundamentals": source.get("fundamentals", {}),
        "Analyst Forecasts": {"provider": analyst.get("provider"), "freshness": analyst.get("freshness"), "coverage": analyst.get("status"), "unavailable_reason": analyst.get("unavailable_reason")},
        "Ownership": {"provider": ownership.get("provider"), "freshness": ownership.get("freshness"), "coverage": ownership.get("status"), "unavailable_reason": ownership.get("unavailable_reason")},
        "Peers": {"provider": peers.get("provider"), "freshness": peers.get("freshness"), "coverage": peers.get("status"), "peer_source": peers.get("peer_source")},
        "Market/Sector": source.get("market_sector", {}),
        "Charts": source.get("charts", {}),
    }
    return "".join(f"<h3>{html.escape(name)}</h3>{_kv_cards([(str(k).replace('_', ' ').title(), v) for k, v in (data or {}).items()], columns='three')}" for name, data in groups.items())


def _score_stack_html(score_stack: dict[str, Any]) -> str:
    labels = [
        ("Composite", "composite_score"),
        ("Technical", "technical_score"),
        ("Momentum", "momentum_score"),
        ("Volume", "volume_score"),
        ("Relative Strength", "relative_strength_score"),
        ("Analyst Alignment", "analyst_alignment_score"),
        ("Fundamental Quality", "fundamental_quality_score"),
        ("Valuation Risk", "valuation_risk_score"),
        ("News/Catalyst", "news_catalyst_score"),
        ("Market/Sector", "market_sector_alignment_score"),
        ("Execution Readiness", "execution_readiness_score"),
    ]
    rows = "".join(_score_row(label, score_stack.get(key)) for label, key in labels)
    missing = ", ".join(score_stack.get("missing_inputs") or []) or "None"
    warnings = ", ".join(score_stack.get("warnings") or []) or "None"
    return f"<div>{rows}</div><p class='note'>Confidence: {html.escape(str(score_stack.get('confidence') or 'Unavailable'))}. Missing inputs: {html.escape(missing)}. Warnings: {html.escape(warnings)}</p>"


def _score_row(label: str, score: Any) -> str:
    pct = _num(score)
    width = max(0, min(100, pct)) if pct is not None else 0
    value = "Unavailable" if pct is None else f"{pct:.0f}"
    return f"<div class='scoreRow'><div>{html.escape(label)}</div><div class='bar'><span style='width:{width:.0f}%'></span></div><strong>{html.escape(value)}</strong></div>"


def _kv_cards(rows: list[tuple[str, Any]], *, columns: str = "two") -> str:
    return f"<div class='grid {html.escape(columns)}'>" + "".join(_card(label, value) for label, value in rows) + "</div>"


def _card(label: str, value: Any, note: Any = None) -> str:
    note_html = f"<div class='note'>{html.escape(_value(note))}</div>" if note not in {None, ""} else ""
    return f"<div class='card'><span class='label'>{html.escape(str(label))}</span><span class='value'>{html.escape(_value(value))}</span>{note_html}</div>"


def _badge(label: str, value: Any, tone: str = "") -> str:
    return f"<span class='badge {html.escape(tone)}'>{html.escape(str(label))}: {html.escape(_value(value))}</span>"


def _entry(setup: dict[str, Any], precision: dict[str, Any] | None = None) -> str:
    if setup.get("ideal_entry_low") is None or setup.get("ideal_entry_high") is None:
        return "Setup not available"
    return f"{display_price(setup.get('ideal_entry_low'), precision or {}, 'ideal_entry_low')} - {display_price(setup.get('ideal_entry_high'), precision or {}, 'ideal_entry_high')}"


def _target_relation(target: Any, analyst: dict[str, Any]) -> str:
    target_num = _num(target)
    avg = _num(analyst.get("average_price_target"))
    high = _num(analyst.get("high_price_target"))
    if target_num is None or avg is None:
        return "Unavailable"
    if high is not None and target_num > high * 1.03:
        return "Qavorel target above high-end analyst target"
    if high is not None and target_num >= high * 0.95:
        return "Qavorel target near high-end analyst target"
    if target_num > avg * 1.08:
        return "Qavorel target above consensus"
    if target_num < avg * 0.92:
        return "Qavorel target below consensus"
    return "Qavorel target near consensus"


def _provider_note(section: dict[str, Any]) -> str:
    provider = section.get("provider") or section.get("analyst_data_provider") or "Unavailable"
    freshness = section.get("freshness") or section.get("data_freshness") or "Unavailable"
    status = section.get("status") or "Unavailable"
    reason = section.get("unavailable_reason")
    extra = f" Unavailable reason: {html.escape(str(reason))}." if reason else ""
    return f"<p class='note'>Provider: {html.escape(str(provider))}. Coverage: {html.escape(str(status))}. Freshness: {html.escape(str(freshness))}.{extra}</p>"


def _news_label(news: dict[str, Any]) -> str:
    if not isinstance(news, dict):
        return "News unavailable - manual review required"
    if news.get("severe_negative_count"):
        return "Severe Negative Catalyst"
    if news.get("negative_count"):
        return "Negative Catalyst"
    if news.get("positive_count"):
        return "Positive Catalyst"
    if news.get("status") in {"unavailable", "disabled"} or news.get("news_gate_status") == "unavailable":
        return "Unavailable - manual review required"
    if news.get("status") == "no_results" or news.get("news_gate_status") == "no_recent_material_news":
        return "No recent material headlines found"
    if news.get("mixed_count"):
        return "Mixed Catalyst"
    return "Catalyst review complete - no severe negative evidence"


def _human_label(value: Any) -> str:
    labels = {
        "severe_negative": "Severe Negative Catalyst",
        "negative": "Negative Catalyst",
        "positive": "Positive Catalyst",
        "mixed": "Mixed Catalyst",
        "passed": "Catalyst review complete",
        "blocked_severe_negative": "Blocked - severe negative catalyst",
        "unavailable": "Unavailable - manual review required",
    }
    text = str(value or "Unavailable")
    return labels.get(text, text.replace("_", " ").title())


def _sma_status(data: dict[str, Any], prefix: str) -> str:
    pieces = []
    for window in ["20", "50", "200"]:
        key = f"{prefix}_above_sma{window}"
        if key in data:
            pieces.append(f"SMA{window}: {'above' if data.get(key) else 'below'}")
    return ", ".join(pieces) if pieces else "Unavailable"


def _recommended_next_step(action: Any, setup: dict[str, Any], news: dict[str, Any]) -> str:
    action_text = str(action or "").lower()
    if news.get("status") in {"unavailable", "disabled"}:
        return "Refresh News"
    if news.get("severe_negative_count"):
        return "Manual Review"
    if setup.get("plan_status") != "complete":
        return "Repair Setup Plan"
    if "pullback" in action_text or setup.get("readiness_status") == "Wait for Pullback":
        return "Wait for Pullback"
    if "breakout" in action_text or setup.get("readiness_status") == "Trigger Pending":
        return "Wait for Breakout"
    if setup.get("readiness_status") in {"Entry Ready", "Entry Zone Active"}:
        return "Run Sandbox Preview"
    return "Manual Review"


def _bool_label(value: Any, true_label: str, false_label: str) -> str:
    return true_label if value is True else false_label


def _yes_no(value: Any) -> str:
    return "Yes" if bool(value) else "No"


def _format_money(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "Unavailable"
    return f"${number:,.2f}"


def _signed_money(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "Unavailable"
    sign = "+" if number >= 0 else ""
    return f"{sign}${number:,.2f}"


def _signed_pct(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "Unavailable"
    sign = "+" if number >= 0 else ""
    return f"{sign}{number:.2f}%"


def _format_pct(value: Any, *, already_pct: bool = False) -> str:
    number = _num(value)
    if number is None:
        return "Unavailable"
    if not already_pct and abs(number) <= 1:
        number *= 100
    return f"{number:.2f}%"


def _format_large(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "Unavailable"
    abs_number = abs(number)
    for suffix, divisor in [("T", 1_000_000_000_000), ("B", 1_000_000_000), ("M", 1_000_000), ("K", 1_000)]:
        if abs_number >= divisor:
            return f"{number / divisor:,.2f}{suffix}"
    return f"{number:,.0f}"


def _value(value: Any) -> str:
    if value is None or value == "":
        return "Unavailable"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, (list, tuple, set)):
        return ", ".join(_value(item) for item in value) if value else "Unavailable"
    if isinstance(value, dict):
        return "Available" if value else "Unavailable"
    return str(value)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _grade_score(grade: Any, missing: list[str], name: str) -> float | None:
    mapping = {"A": 90.0, "B": 75.0, "C": 55.0, "D": 35.0, "F": 15.0}
    value = mapping.get(str(grade or "").upper())
    if value is None:
        missing.append(name)
    return value


def _analyst_alignment_score(analyst: dict[str, Any], missing: list[str]) -> float | None:
    if analyst.get("status") != "available":
        missing.append("analyst forecasts")
        return None
    upside = _num(analyst.get("upside_downside_to_average_pct"))
    recommendation = str(analyst.get("rating_consensus") or "").lower()
    base = 55.0
    if upside is not None:
        base += max(-25.0, min(30.0, upside))
    if recommendation in {"buy", "strong_buy"}:
        base += 10
    elif recommendation in {"sell", "strong_sell", "underperform"}:
        base -= 15
    return max(0.0, min(100.0, round(base, 1)))


def _news_score(news: dict[str, Any], missing: list[str]) -> float | None:
    if news.get("status") in {"unavailable", "disabled"}:
        missing.append("news")
        return None
    if news.get("severe_negative_count"):
        return 10.0
    if news.get("negative_count"):
        return 35.0
    if news.get("positive_count"):
        return 75.0
    return 58.0


def _sentiment_alignment_score(sentiment: dict[str, Any], missing: list[str]) -> float | None:
    status = sentiment.get("sentiment_gate_status")
    if not status:
        missing.append("market/sector sentiment")
        return None
    return {"passed": 78.0, "warning": 58.0, "penalized": 42.0, "blocked": 12.0, "unavailable": None}.get(status, 50.0)


def _execution_score(setup: dict[str, Any]) -> float:
    if setup.get("plan_status") != "complete":
        return 10.0
    readiness = setup.get("readiness_status")
    if readiness in {"Entry Ready", "Entry Zone Active"}:
        return 78.0
    if readiness in {"Trigger Pending", "Wait for Pullback"}:
        return 52.0
    if readiness == "Weak R/R":
        return 35.0
    return 30.0


def _score_label(score: Any) -> str:
    number = _num(score)
    if number is None:
        return "Unavailable"
    if number >= 82:
        return "Strong Bullish"
    if number >= 68:
        return "Bullish"
    if number >= 55:
        return "Neutral Bullish"
    if number >= 45:
        return "Neutral"
    if number >= 30:
        return "Cautious"
    return "Bearish"


def _score_value_100(value: Any) -> str:
    number = _num(value)
    return "Unavailable" if number is None else f"{number:.1f} / 100"


def _score_confidence(available: list[float], missing: list[str]) -> str:
    if len(available) >= 8 and not missing:
        return "high"
    if len(available) >= 6:
        return "medium"
    if available:
        return "low"
    return "unavailable"


def _section(title: str, body: str) -> str:
    return f"<section class='panel'><h2>{html.escape(title)}</h2>{body}</section>"


def _metric(label: str, value: Any) -> str:
    return f"<div class='metric'>{html.escape(label)}<strong>{html.escape(str(value if value is not None else 'Unavailable'))}</strong></div>"


def _table(data: dict[str, Any]) -> str:
    rows = []
    for key, value in data.items():
        if isinstance(value, (dict, list)):
            value = json.dumps(value, default=str)[:800]
        rows.append(f"<tr><th>{html.escape(str(key).replace('_', ' ').title())}</th><td>{html.escape(str(value))}</td></tr>")
    return f"<table>{''.join(rows)}</table>" if rows else "<p>Unavailable.</p>"


def _list(items: list[Any], *, css_class: str = "") -> str:
    cls = f" class='{html.escape(css_class)}'" if css_class else ""
    return f"<ul{cls}>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in items) + "</ul>" if items else "<p>Unavailable.</p>"


def _news_html(news: dict[str, Any]) -> str:
    headlines = news.get("top_headlines") or []
    body = _table({key: value for key, value in news.items() if key != "top_headlines"})
    if headlines:
        body += "<h3>Headlines</h3><ul>" + "".join(f"<li>{html.escape(str(item.get('headline')))} - {html.escape(str(item.get('source')))}</li>" for item in headlines) + "</ul>"
    return body


def _verdict_html(payload: dict[str, Any]) -> str:
    verdict = payload.get("verdict", {})
    setup = payload.get("setup_plan", {})
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
    return _table(
        {
            "trend_view": verdict.get("trend_view") or verdict.get("overall_label"),
            "setup_action": verdict.get("setup_action"),
            "execution_readiness": verdict.get("execution_readiness"),
            "reason_summary": verdict.get("reason_summary"),
            "setup_status": setup.get("readiness_status"),
            "activation": setup.get("activation_trigger"),
            "displayed_rr": rr.get("displayed_rr"),
            "displayed_rr_basis": rr.get("displayed_rr_basis"),
            "stop_realism": setup.get("stop_realism_label"),
            "risk_action_impact": setup.get("risk_action_impact"),
        }
    )


def _semantics_html(payload: dict[str, Any]) -> str:
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    if not semantics:
        return "<p>Decision semantics unavailable.</p>"
    rr = semantics.get("reward_risk_framework", {})
    stops = semantics.get("stop_framework", {})
    event = semantics.get("event_reaction", {})
    volatility = semantics.get("volatility_profile", {})
    precision = semantics.get("precision_policy", {})
    return _table(
        {
            "trend_view": semantics.get("trend_view"),
            "trade_action": semantics.get("trade_action"),
            "execution_readiness": semantics.get("execution_readiness"),
            "primary_timeframe": semantics.get("primary_timeframe"),
            "tactical_stop": (stops.get("tactical_stop") or {}).get("level") or "Unavailable",
            "structural_invalidation": display_price((stops.get("structural_invalidation") or {}).get("level"), precision, "structural_invalidation"),
            "rr_to_target_1_tactical": rr.get("rr_to_target_1_tactical") or "Unavailable",
            "rr_to_target_1_structural": rr.get("rr_to_target_1_structural") or "Unavailable",
            "displayed_rr_basis": rr.get("displayed_rr_basis"),
            "event_reaction": event.get("post_event_risk_label"),
            "news_reaction_state": semantics.get("news_reaction_state"),
            "volatility_risk": volatility.get("volatility_risk_label"),
            "reason_summary": semantics.get("reason_summary"),
        }
    )


def _setup_table(payload: dict[str, Any]) -> str:
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    precision = semantics.get("precision_policy", {}) if isinstance(semantics.get("precision_policy"), dict) else {}
    rows = {
        "setup_type": setup.get("setup_type"),
        "readiness_status": setup.get("readiness_status"),
        "current_price": display_price(setup.get("current_price"), precision, "current_price"),
        "ideal_entry_low": display_price(setup.get("ideal_entry_low"), precision, "ideal_entry_low"),
        "ideal_entry_high": display_price(setup.get("ideal_entry_high"), precision, "ideal_entry_high"),
        "target_1": display_price(setup.get("target_1"), precision, "target_1"),
        "target_2": display_price(setup.get("target_2"), precision, "target_2"),
        "tactical_invalidation": display_price(setup.get("tactical_invalidation"), precision, "tactical_invalidation"),
        "structural_invalidation": display_price(setup.get("structural_invalidation") or setup.get("invalidation_level"), precision, "structural_invalidation"),
        "displayed_rr_basis": (semantics.get("reward_risk_framework") or {}).get("displayed_rr_basis"),
        "reward_risk_from_entry": setup.get("reward_risk_from_entry"),
        "reward_risk_from_current": setup.get("reward_risk_from_current"),
        "stop_realism_label": setup.get("stop_realism_label"),
        "risk_action_impact": setup.get("risk_action_impact"),
        "activation_trigger": setup.get("activation_trigger"),
    }
    return _table(rows)


def _chart_img(chart: dict[str, Any]) -> str:
    path = chart.get("path")
    src = _image_src(path)
    return f"<div class='chart'><img src='{src}' alt='{html.escape(str(chart.get('name')))}'><div class='small'>{html.escape(str(chart.get('name')))} - {html.escape(str(chart.get('source_label')))} - {html.escape(str(chart.get('generated_at')))}</div></div>"


def _tearsheet_img(tearsheet: dict[str, Any]) -> str:
    src = _image_src(tearsheet.get("path"))
    if not src:
        return "<p>Combined tear sheet unavailable.</p>"
    return f"<div class='chart'><img src='{src}' alt='Qavorel ticker-analysis combined tear sheet'><div class='small'>Combined tear sheet - labeled price, Fibonacci, RSI, relative strength, sentiment, and risk panels.</div></div>"


def _image_src(path_value: Any) -> str:
    path = Path(str(path_value or ""))
    if not path.is_file():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _safe_symbol(value: str) -> str:
    return "".join(ch for ch in str(value or "UNKNOWN").upper() if ch.isalnum() or ch in {"-", "."}) or "UNKNOWN"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
