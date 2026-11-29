from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.analysis.ticker.ticker_chart_pack import generate_chart_pack
from projects.alphahunter.analysis.ticker.ticker_attachment_packaging import TickerAttachmentPolicy, build_attachment_package
from projects.alphahunter.analysis.ticker.ticker_attachment_validator import validate_ticker_attachments
from projects.alphahunter.analysis.ticker.ticker_chart_quality import validate_ticker_charts
from projects.alphahunter.analysis.ticker.ticker_email_integration import build_ticker_analysis_email
from projects.alphahunter.analysis.ticker.ticker_fibonacci import compute_fibonacci
from projects.alphahunter.analysis.ticker.ticker_news_integration import summarize_news
from projects.alphahunter.analysis.ticker.ticker_relative_strength import compute_relative_strength
from projects.alphahunter.analysis.ticker.ticker_resolver import resolve_ticker
from projects.alphahunter.analysis.ticker.ticker_setup_plan import build_setup_plan
from projects.alphahunter.analysis.ticker.ticker_tearsheet import generate_ticker_tearsheet
from projects.alphahunter.analysis.ticker.ticker_technical_analysis import compute_technical_indicators
from projects.alphahunter.analysis.ticker.ticker_verdict import build_grades, build_verdict
from projects.alphahunter.analysis.ticker.ticker_volume_analysis import analyze_volume
from projects.alphahunter.automation.smart_profiles.profile_defaults import profile_definitions


def _rows(count: int = 240) -> list[dict[str, object]]:
    rows = []
    price = 100.0
    for idx in range(count):
        price += 0.25
        rows.append(
            {
                "date": f"2026-01-{(idx % 28) + 1:02d}",
                "open": price - 0.5,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "volume": 1_000_000 + idx * 1_000,
            }
        )
    return rows


def test_ticker_analysis_profile_exists():
    assert "ticker-analysis" in profile_definitions()


def test_resolver_handles_ticker_lowercase_and_company_name():
    assert resolve_ticker("aapl").resolved_symbol == "AAPL"
    company = resolve_ticker("Apple")
    assert company.resolved_symbol == "AAPL"
    assert company.confidence >= 0.9


def test_company_name_unknown_returns_ambiguity_error():
    result = resolve_ticker("Some Unknown Company")
    assert result.errors


def test_technical_indicators_compute_sma_rsi_macd():
    technical = compute_technical_indicators(_rows())
    assert technical["sma_50"] is not None
    assert technical["sma_200"] is not None
    assert technical["rsi_14"] is not None
    assert technical["macd_line"] is not None


def test_fibonacci_and_volume_relative_volume_compute():
    rows = _rows()
    technical = compute_technical_indicators(rows)
    fib = compute_fibonacci(rows, current_price=technical["current_price"])
    volume = analyze_volume(rows, technical)
    assert fib["levels"]["61.8%"] is not None
    assert volume["relative_volume"] is not None


def test_setup_plan_requires_ohlcv_and_hides_missing_levels():
    missing = build_setup_plan({"status": "unavailable"}, {"status": "unavailable"}, {})
    assert missing["plan_status"] == "unavailable"
    assert missing.get("target_1") is None


def test_setup_plan_includes_entry_targets_invalidation_when_valid():
    rows = _rows()
    technical = compute_technical_indicators(rows)
    volume = analyze_volume(rows, technical)
    relative = compute_relative_strength(rows, rows, rows, sector_etf="XLK")
    setup = build_setup_plan(technical, volume, relative)
    assert setup["plan_status"] == "complete"
    assert setup["ideal_entry_low"] is not None
    assert setup["target_1"] is not None
    assert setup["invalidation_level"] is not None


def test_news_unavailable_is_not_marked_clean():
    news = summarize_news({"status": "unavailable", "provider": "fixture"})
    assert news["news_gate_status"] == "unavailable"
    assert "manual review" in news["news_impact_on_view"].lower()


def test_chart_pack_generates_pngs_with_source_labels(tmp_path: Path):
    rows = _rows()
    technical = compute_technical_indicators(rows)
    fib = compute_fibonacci(rows, current_price=technical["current_price"])
    charts = generate_chart_pack(
        ticker="AAPL",
        output_dir=tmp_path,
        rows=rows,
        technical=technical,
        fibonacci=fib,
        relative_strength={},
        spy_rows=rows,
        sector_rows=rows,
        sector_etf="XLK",
        source_label="fixture OHLCV",
    )
    assert len(charts["charts"]) == 6
    for chart in charts["charts"]:
        assert Path(chart["path"]).exists()
        assert chart["source_label"] == "fixture OHLCV"
        assert chart["metadata"]["has_visible_title"] is True
        assert chart["metadata"]["has_source_footer"] is True


def test_verdict_contains_bullish_and_bearish_reasons():
    rows = _rows()
    technical = compute_technical_indicators(rows)
    volume = analyze_volume(rows, technical)
    relative = compute_relative_strength(rows, rows, rows, sector_etf="XLK")
    setup = build_setup_plan(technical, volume, relative)
    news = summarize_news({"status": "checked", "provider": "fixture", "news_gate_status": "passed", "headlines": []})
    grades = build_grades(
        technical=technical,
        momentum={"rsi_14": technical["rsi_14"], "macd_histogram": technical["macd_histogram"], "roc_20d": technical["roc_20d"]},
        volume=volume,
        relative_strength=relative,
        sentiment={"sentiment_gate_status": "passed"},
        news=news,
        setup_plan=setup,
        fundamental_grade={"grade": "B"},
    )
    payload = {"qavorel_grades": grades, "setup_plan": setup, "technical_indicators": technical, "news_catalyst": news, "sentiment_evidence": {"sentiment_gate_status": "passed"}}
    verdict = build_verdict(payload)
    assert verdict["bullish_case"]
    assert verdict["bearish_case"]
    assert verdict["trend_view"]
    assert verdict["setup_action"]
    assert verdict["execution_readiness"]


def test_ticker_analysis_email_uses_global_contract():
    payload = {
        "ticker_resolution": {"resolved_symbol": "AAPL"},
        "quote": {"current_price": 190.0},
        "setup_plan": {"readiness_status": "Entry Zone Active", "ideal_entry_low": 188, "ideal_entry_high": 190, "target_1": 200, "target_2": 210, "invalidation_level": 184, "reward_risk_from_current": 2.0},
        "verdict": {"overall_label": "Neutral Bullish"},
        "market_sentiment": {"market_regime_label": "Constructive"},
        "sector_sentiment": {"sector_regime_label": "Sector Supportive"},
        "news_catalyst": {"news_gate_status": "passed"},
        "charts": {"charts": [{"path": "price_ma_volume.png"}]},
        "source_confidence": {"quote": {"provider": "fixture"}},
        "safety_status": {"research_only": True, "production_live_orders_placed": 0},
        "output_paths": {"html": "report.html"},
    }
    contract = build_ticker_analysis_email(payload)
    assert contract.email_kind == "ticker_analysis"
    assert "Qavorel Ticker Analysis" in contract.subject
    assert "cid:qavorel-logo-horizontal" in contract.html_body


def test_structural_invalidation_warns_when_stop_is_too_wide():
    rows = _rows()
    technical = compute_technical_indicators(rows)
    technical["recent_swing_low"] = technical["current_price"] * 0.45
    volume = analyze_volume(rows, technical)
    relative = compute_relative_strength(rows, rows, rows, sector_etf="XLK")
    setup = build_setup_plan(technical, volume, relative)
    assert setup["structural_invalidation"] < setup["current_price"]
    assert setup["tactical_invalidation"] is not None
    assert setup["reward_risk_basis"] == "tactical_stop"
    assert any("Structural invalidation remains research context" in item for item in setup["warnings"])


def test_ticker_attachment_policy_defaults_to_tearsheet_pdf_and_html(tmp_path: Path):
    payload = _artifact_payload(tmp_path)
    manifest = build_attachment_package(payload, tmp_path, TickerAttachmentPolicy(attachments_enabled=True))
    roles = [item["role"] for item in manifest["attachments"]]
    assert "combined_tearsheet" in roles
    assert "pdf_report" in roles
    assert "self_contained_html" in roles
    assert "individual_chart" not in roles
    pdf = next(item for item in manifest["attachments"] if item["role"] == "pdf_report")
    assert pdf["media_type"] == "application/pdf"
    pdf_bytes = Path(pdf["path"]).read_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"/Logo" in pdf_bytes
    html_report = next(item for item in manifest["attachments"] if item["role"] == "self_contained_html")
    assert html_report["media_type"] == "text/html"
    html_text = Path(html_report["path"]).read_text(encoding="utf-8")
    assert "<html" in html_text.lower()
    assert "data:image/png;base64," in html_text
    assert "/Users/" not in html_text
    assert any(item["content_id"] == "qavorel-ticker-tearsheet-AAPL" for item in manifest["inline_images"])


def test_self_contained_report_has_embedded_images_and_no_local_paths(tmp_path: Path):
    payload = _artifact_payload(tmp_path)
    manifest = build_attachment_package(payload, tmp_path, TickerAttachmentPolicy(attachments_enabled=True, attach_self_contained_html=True))
    report = next(item for item in manifest["attachments"] if item["role"] == "self_contained_html")
    text = Path(report["path"]).read_text(encoding="utf-8")
    assert "data:image/png;base64," in text
    assert "/Users/" not in text
    assert "charts/price_ma_volume.png" not in text


def test_attachment_and_chart_validators_pass(tmp_path: Path):
    payload = _artifact_payload(tmp_path)
    build_attachment_package(payload, tmp_path, TickerAttachmentPolicy(attachments_enabled=True, attach_report_zip=True, attach_json=True))
    attachment = validate_ticker_attachments(ticker="AAPL", base_dir=tmp_path)
    chart = validate_ticker_charts(ticker="AAPL", base_dir=tmp_path)
    assert attachment["status"] == "passed"
    assert chart["status"] == "passed"


def _artifact_payload(tmp_path: Path) -> dict[str, object]:
    rows = _rows()
    technical = compute_technical_indicators(rows)
    fib = compute_fibonacci(rows, current_price=technical["current_price"])
    charts = generate_chart_pack(
        ticker="AAPL",
        output_dir=tmp_path,
        rows=rows,
        technical=technical,
        fibonacci=fib,
        relative_strength={},
        spy_rows=rows,
        sector_rows=rows,
        sector_etf="XLK",
        source_label="fixture OHLCV",
    )
    setup = {
        "readiness_status": "Weak R/R",
        "plan_status": "complete",
        "ideal_entry_low": 188,
        "ideal_entry_high": 190,
        "target_1": 200,
        "target_2": 210,
        "invalidation_level": 140,
        "reward_risk_from_current": 0.9,
        "invalidation_type": "structural",
        "invalidation_distance_pct": 26,
        "invalidation_distance_atr": 6.2,
        "stop_realism_label": "Structural invalidation only; tactical stop not available",
        "risk_action_impact": "Analysis only until a tighter risk definition forms.",
    }
    payload: dict[str, object] = {
        "generated_at": "2026-06-04T13:00:00Z",
        "input": "AAPL",
        "ticker_resolution": {"resolved_symbol": "AAPL", "company_name": "Apple Inc."},
        "quote": {"current_price": 190.0},
        "ohlcv_summary": {"provider": "fixture", "bar_count": len(rows)},
        "technical_indicators": technical,
        "fibonacci": fib,
        "charts": charts,
        "setup_plan": setup,
        "verdict": {"trend_view": "Neutral Bullish", "overall_label": "Neutral Bullish", "setup_action": "Analysis only - weak current reward/risk", "execution_readiness": "not execution ready - weak R/R", "reason_summary": "Weak R/R."},
        "market_sentiment": {"market_regime_label": "Constructive"},
        "sector_sentiment": {"sector_regime_label": "Sector Supportive"},
        "news_catalyst": {"news_gate_status": "passed"},
        "source_confidence": {"quote": {"provider": "fixture"}},
        "safety_status": {"research_only": True},
        "_ohlcv_rows": rows,
    }
    payload["tearsheet"] = generate_ticker_tearsheet(payload, tmp_path)
    payload.pop("_ohlcv_rows", None)
    html_path = tmp_path / "latest_ticker_analysis.html"
    json_path = tmp_path / "latest_ticker_analysis.json"
    html_path.write_text("<html><body><img src='charts/price_ma_volume.png'></body></html>", encoding="utf-8")
    payload["output_paths"] = {"html": str(html_path), "json": str(json_path)}
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload
