"""Generate sample Qavorel emails for global contract quality checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .email_cards import blocked_summary_card, earnings_candidate_card, earnings_compact_card, failure_card, order_card, portfolio_card, risk_note_card
from .email_contract import build_contract
from .email_quality import check_email_html, write_quality
from .email_types import EmailSection

OUT = Path("projects/alphahunter/output/automation/email_fixtures")


def generate_fixtures(kind: str | None = None) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    if kind in {"ticker-analysis", "ticker_analysis"}:
        return _generate_ticker_analysis_fixture()
    contracts = {
        "sample_sp500_research": _contract("sp500_research", "Qavorel S&P 500 Nightly Brief - 2026-06-04", "S&P 500 Nightly Brief"),
        "sample_earnings_calendar": _earnings_contract(),
        "sample_sandbox_buy": _sandbox_buy_contract(),
        "sample_sandbox_sell": _sandbox_sell_contract(),
        "sample_portfolio": _portfolio_contract(),
        "sample_production_preview": _production_preview_contract(),
        "sample_failure_alert": _failure_contract(),
    }
    results = []
    for name, contract in contracts.items():
        html_path = OUT / f"{name}.html"
        text_path = OUT / f"{name}.txt"
        html_path.write_text(contract.html_body, encoding="utf-8")
        text_path.write_text(contract.plain_text_body, encoding="utf-8")
        quality = check_email_html(contract.html_body, subject=contract.subject, email_kind=contract.email_kind, test_mode=contract.test_mode, inline_images=contract.inline_images)
        results.append({"name": name, "email_kind": contract.email_kind, "html": str(html_path), "text": str(text_path), "quality": quality})
    payload = {"status": "failed" if any(item["quality"].get("errors") for item in results) else "passed", "fixtures": results}
    (OUT / "latest_email_fixtures.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_quality({"status": payload["status"], "results": [{"path": item["html"], **item["quality"]} for item in results], "errors": [err for item in results for err in item["quality"].get("errors", [])], "warnings": [warn for item in results for warn in item["quality"].get("warnings", [])]})
    return payload


def _generate_ticker_analysis_fixture() -> dict[str, Any]:
    from projects.alphahunter.analysis.ticker.ticker_analysis_types import TickerAnalysisRequest
    from projects.alphahunter.analysis.ticker.ticker_attachment_packaging import TickerAttachmentPolicy, build_attachment_package
    from projects.alphahunter.analysis.ticker.ticker_chart_pack import generate_chart_pack
    from projects.alphahunter.analysis.ticker.ticker_email_integration import build_ticker_analysis_email
    from projects.alphahunter.analysis.ticker.ticker_fibonacci import compute_fibonacci
    from projects.alphahunter.analysis.ticker.ticker_report_renderer import render_ticker_analysis_html
    from projects.alphahunter.analysis.ticker.ticker_tearsheet import generate_ticker_tearsheet
    from projects.alphahunter.analysis.ticker.ticker_technical_analysis import compute_technical_indicators

    sample_dir = OUT / "ticker_analysis_artifacts"
    sample_dir.mkdir(parents=True, exist_ok=True)
    rows = _fixture_rows()
    technical = compute_technical_indicators(rows)
    fib = compute_fibonacci(rows, current_price=technical.get("current_price"))
    payload = {
        "schema_version": "M28A.1.fixture",
        "generated_at": "2026-06-04T13:00:00Z",
        "input": "CRDO",
        "request": TickerAnalysisRequest(input_text="CRDO", run_id="fixture", send_email=True, attachments_enabled=True).to_dict(),
        "ticker_resolution": {"resolved_symbol": "CRDO", "company_name": "Credo Technology Group", "sector": "Information Technology"},
        "quote": {"current_price": 217.5, "quote_provider": "fixture", "quote_freshness": "fresh"},
        "ohlcv_summary": {"provider": "fixture", "bar_count": len(rows), "last_bar_date": "2026-06-04"},
        "technical_indicators": technical,
        "fibonacci": fib,
        "volume_analysis": {"volume_confirmation_label": "volume confirming"},
        "relative_strength": {"relative_strength_label": "strong"},
        "setup_plan": {
            "readiness_status": "Weak R/R",
            "plan_status": "complete",
            "ideal_entry_low": 197.65,
            "ideal_entry_high": 220.76,
            "target_1": 269.89,
            "target_2": 300.37,
            "invalidation_level": 86.49,
            "reward_risk_from_entry": 1.4,
            "reward_risk_from_current": 0.4,
            "invalidation_type": "structural",
            "invalidation_distance_pct": 60.24,
            "invalidation_distance_atr": 9.2,
            "stop_realism_label": "Structural invalidation only; tactical stop not available",
            "risk_action_impact": "Analysis only until a tighter risk definition forms.",
            "plan_source": "fixture",
        },
        "verdict": {
            "overall_label": "Neutral Bullish",
            "trend_view": "Neutral Bullish",
            "setup_action": "Analysis only - weak current reward/risk",
            "execution_readiness": "not execution ready - weak R/R",
            "reason_summary": "Neutral Bullish trend context, but current reward/risk is weak.",
            "bullish_case": ["Trend and relative strength are constructive."],
            "bearish_case": ["Current reward/risk is not compelling yet."],
            "what_would_change_view": ["A tighter tactical stop and better entry would improve the setup."],
        },
        "market_sentiment": {"market_regime_label": "Constructive"},
        "sector_sentiment": {"sector_regime_label": "Sector Supportive"},
        "sentiment_evidence": {"sentiment_gate_status": "passed"},
        "news_catalyst": {"status": "checked", "news_gate_status": "passed", "top_headlines": []},
        "fundamentals": {"status": "available"},
        "fundamental_grade": {"growth_grade": "A", "profitability_grade": "C", "valuation_grade": "D", "balance_sheet_grade": "B", "composite_fundamental_grade": "B"},
        "source_confidence": _source(),
        "safety_status": {"research_only": True, "production_live_orders_placed": 0, "broker_actions": "none"},
        "broker_preview_called": False,
        "broker_place_called": False,
        "_ohlcv_rows": rows,
    }
    payload["charts"] = generate_chart_pack(ticker="CRDO", output_dir=sample_dir, rows=rows, technical=technical, fibonacci=fib, relative_strength={}, spy_rows=rows, sector_rows=rows, sector_etf="XLK", source_label="fixture OHLCV")
    payload["tearsheet"] = generate_ticker_tearsheet(payload, sample_dir)
    payload.pop("_ohlcv_rows", None)
    report_path = sample_dir / "latest_ticker_analysis.html"
    json_path = sample_dir / "latest_ticker_analysis.json"
    report_path.write_text(render_ticker_analysis_html(payload), encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    payload["output_paths"] = {"html": str(report_path), "json": str(json_path)}
    manifest = build_attachment_package(payload, sample_dir, TickerAttachmentPolicy(attachments_enabled=True, attach_report_zip=True, attach_json=True))
    payload["attachment_manifest"] = manifest
    contract = build_ticker_analysis_email(payload, attachments_enabled=True, attachment_manifest=manifest)
    email_path = OUT / "sample_ticker_analysis_email.html"
    email_path.write_text(contract.html_body, encoding="utf-8")
    (OUT / "sample_ticker_analysis_report.html").write_text(report_path.read_text(encoding="utf-8"), encoding="utf-8")
    tear_src = Path(str(payload["tearsheet"]["path"]))
    if tear_src.exists():
        (OUT / "sample_ticker_analysis_tearsheet.png").write_bytes(tear_src.read_bytes())
    zip_src = next((Path(str(item["path"])) for item in manifest.get("attachments", []) if item.get("role") == "report_zip"), None)
    if zip_src and zip_src.exists():
        (OUT / "sample_ticker_analysis_report.zip").write_bytes(zip_src.read_bytes())
    quality = check_email_html(contract.html_body, subject=contract.subject, email_kind=contract.email_kind, inline_images=contract.inline_images)
    payload_out = {"status": "failed" if quality.get("errors") else "passed", "fixtures": [{"name": "sample_ticker_analysis", "email_kind": "ticker_analysis", "html": str(email_path), "quality": quality}]}
    (OUT / "latest_email_fixtures.json").write_text(json.dumps(payload_out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_quality({"status": payload_out["status"], "results": [{"path": str(email_path), **quality}], "errors": quality.get("errors", []), "warnings": quality.get("warnings", [])})
    return payload_out


def _contract(email_kind: str, subject: str, title: str) -> Any:
    return build_contract(
        email_kind=email_kind,
        subject=subject,
        hero_title=title,
        hero_subtitle="Generated sample fixture.",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Items", "value": 1}, {"label": "Warnings", "value": 0}, {"label": "Live Orders", "value": 0}, {"label": "Status", "value": "Sample"}],
        main_sections=[EmailSection("Sample", "<p>Sample research content.</p>", text="Sample research content.", section_id="sample")],
        source_confidence=_source(),
        safety_status={"workflow": "research only", "production_endpoint_used": False, "live_orders_placed": 0},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
        attachments_enabled=False,
    )


def _earnings_contract() -> Any:
    item = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "report_date": "2026-06-04",
        "report_time": "afterhours",
        "current_price": 200,
        "liquidity_status": "passed",
        "setup_type": "Earnings Calendar Setup",
        "setup_plan_status": "generated",
        "setup_score_source": "full setup engine",
        "entry_low": 198,
        "entry_high": 202,
        "target_1": 210,
        "target_2": 218,
        "invalidation": 193,
        "reward_risk": "2.5",
        "time_horizon": "1-5 trading days around earnings risk window",
        "activation_trigger": "Review only after confirming earnings timing, spread, and event-risk policy.",
        "final_action": "setup_review",
        "news_gate_status": "passed",
    }
    analysis_item = {
        "ticker": "MSFT",
        "company_name": "Microsoft Corp.",
        "report_date": "2026-06-04",
        "report_time": "premarket",
        "bucket": "analysis_only_event_risk",
        "user_facing_action": "Analysis only - earnings event risk active",
        "setup_plan_status": "generated",
        "news_gate_status": "passed",
        "next_check": "Wait for post-event quote/news refresh.",
    }
    return build_contract(
        email_kind="earnings_calendar",
        subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04",
        hero_title="Earnings Calendar Brief - Tomorrow",
        hero_subtitle="Target date 2026-06-04 - source nasdaq - session all",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Candidates", "value": 3}, {"label": "Eligible", "value": 1}, {"label": "Blocked", "value": 1}, {"label": "Live Orders", "value": 0}],
        main_sections=[
            EmailSection("Eligible Earnings Setups", earnings_candidate_card(item, index=1), text="AAPL setup card.", section_id="eligible_earnings_setups"),
            EmailSection("Analysis Only - Event Risk", earnings_compact_card(analysis_item, index=1), text="MSFT analysis-only event risk.", section_id="analysis_only_event_risk"),
            EmailSection("Blocked Candidates Summary", blocked_summary_card("Blocked - below minimum price", ["LOWP"]), text="Blocked - below minimum price: LOWP", section_id="blocked_summary"),
            EmailSection("Earnings Risk Notes", risk_note_card("Do not hold through earnings by default."), text="Do not hold through earnings by default.", section_id="risk"),
        ],
        source_confidence=_source(),
        safety_status={"workflow": "research only", "production_endpoint_used": False, "live_orders_placed": 0},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _sandbox_buy_contract() -> Any:
    order = {"ticket": {"ticker": "META", "quantity": 10, "limit_price": 617.68, "quote_provider": "etrade", "quote_realtime_status": "realtime", "news_gate_status": "passed", "environment": "sandbox"}, "preview_status": "succeeded", "place_status": "succeeded", "qavorel_order_id": "QAV-1", "order_id": "SANDBOX123"}
    return build_contract(
        email_kind="sandbox_order_buy",
        subject="Qavorel Sandbox Paper Orders - 1 Placed - 2026-06-04",
        hero_title="Sandbox Paper Orders",
        hero_subtitle="1 placed. Sandbox workflow only.",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Placed", "value": 1}, {"label": "Quantity", "value": 10}, {"label": "Live Orders", "value": 0}, {"label": "Status", "value": "Sample"}],
        main_sections=[EmailSection("Sandbox Orders", order_card(order, index=1), text="META order.", section_id="orders")],
        source_confidence=_source(broker=True),
        safety_status={"environment": "sandbox", "production_endpoint_used": False, "live_orders_placed": 0, "preview_before_place": "yes"},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _sandbox_sell_contract() -> Any:
    order = {"ticket": {"ticker": "META", "quantity": 10, "limit_price": 620.0, "sell_quote_provider": "yfinance", "sell_quote_freshness": "fresh", "environment": "sandbox"}, "preview_status": "succeeded", "place_status": "succeeded", "qavorel_order_id": "QAV-2", "order_id": "SANDBOX456"}
    return build_contract(
        email_kind="sandbox_order_sell",
        subject="Qavorel Sandbox Paper Sell Orders - 1 Placed - 2026-06-04",
        hero_title="Sandbox Paper Sell Orders",
        hero_subtitle="Sandbox sell-to-close workflow.",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Placed", "value": 1}, {"label": "Quantity", "value": 10}, {"label": "Live Orders", "value": 0}, {"label": "Status", "value": "Sample"}],
        main_sections=[EmailSection("Sandbox Sell Orders", order_card(order, index=1, sell=True), text="META sell.", section_id="orders")],
        source_confidence=_source(broker=True),
        safety_status={"environment": "sandbox", "production_endpoint_used": False, "live_orders_placed": 0, "preview_before_place": "yes"},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _portfolio_contract() -> Any:
    return build_contract(
        email_kind="sandbox_portfolio",
        subject="Qavorel Sandbox Portfolio - 2026-06-04",
        hero_title="Sandbox Portfolio",
        hero_subtitle="Fixed-share exposure report.",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "P/L", "value": "$15.10"}, {"label": "Return", "value": "0.11%"}, {"label": "Winners", "value": 2}, {"label": "Losers", "value": 4}],
        main_sections=[EmailSection("Portfolio", portfolio_card({"ticker": "META", "quantity": 10, "entry_price": 617.68, "last_price": 622.71, "unrealized_pnl": 50.30, "return_pct": 0.81, "portfolio_weight": 43.7}, index=1), text="META position.", section_id="portfolio")],
        source_confidence=_source(),
        safety_status={"workflow": "research only", "production_endpoint_used": False, "live_orders_placed": 0},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _production_preview_contract() -> Any:
    return build_contract(
        email_kind="production_preview",
        subject="Qavorel Production Preview - 1 Previewed - 2026-06-04",
        hero_title="Production Preview",
        hero_subtitle="Production preview only. No production order was placed.",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Previewed", "value": 1}, {"label": "Quantity", "value": 1}, {"label": "Place Called", "value": "false"}, {"label": "Live Orders", "value": 0}],
        main_sections=[EmailSection("No-Place Enforcement", "<p>Production place called: false. Live order placed: false. No production order was placed.</p>", text="No production order was placed.", section_id="no_place")],
        source_confidence=_source(broker=True),
        safety_status={"environment": "production preview-only", "production_place_called": False, "live_order_placed": False},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _failure_contract() -> Any:
    return build_contract(
        email_kind="failure_alert",
        subject="Qavorel Alert - reliability - failure - 2026-06-04",
        hero_title="Qavorel Alert",
        hero_subtitle="Failed closed at stage: reliability",
        generated_at="2026-06-04T13:00:00Z",
        summary_metrics=[{"label": "Stage", "value": "reliability"}, {"label": "Broker Place", "value": "false"}, {"label": "Live Orders", "value": 0}, {"label": "Status", "value": "Sample"}],
        main_sections=[EmailSection("Failure Details", failure_card({"profile": "reliability", "stage": "fixture", "next_command": "python3 -m projects.alphahunter.automation.run_premarket --profile-doctor"}), text="Failure details.", section_id="failure")],
        source_confidence=_source(),
        safety_status={"failed_closed": True, "production_endpoint_used": False, "live_orders_placed": 0},
        report_status={"attachments_enabled": False, "html_report": "written", "plain_text": "included"},
    )


def _source(*, broker: bool = False) -> dict[str, Any]:
    return {
        "quote": {"provider": "etrade", "freshness": "realtime", "fetched_at": "2026-06-04T13:00:00Z"},
        "news": {"provider": "finnhub", "status": "passed", "checked_count": 1, "unavailable_count": 0, "gate_impact": "sandbox allowed" if broker else "research label only"},
        "setup": {"source": "full setup engine", "plan_source": "repaired"},
        "broker": {"environment": "sandbox" if broker else "none", "production_endpoint_used": False, "live_orders_placed": 0},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Qavorel global email fixtures.")
    parser.add_argument("--generate", nargs="?", const="all")
    args = parser.parse_args(argv)
    payload = generate_fixtures(None if args.generate in {None, "all"} else str(args.generate))
    print(f"{PRODUCT_BRAND} email fixtures: {payload.get('status')}")
    print("Fixtures: projects/alphahunter/output/automation/email_fixtures/")
    return 0 if payload.get("status") == "passed" else 2


def _fixture_rows() -> list[dict[str, object]]:
    rows = []
    price = 110.0
    for idx in range(240):
        price += 0.35
        rows.append({"date": f"2026-01-{(idx % 28) + 1:02d}", "open": price - 0.7, "high": price + 1.4, "low": price - 1.2, "close": price, "volume": 1_200_000 + idx * 2_500})
    return rows


if __name__ == "__main__":
    raise SystemExit(main())
