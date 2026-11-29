from __future__ import annotations

from pathlib import Path

from projects.alphahunter.analysis.ticker.ticker_analysis_quality import quality_payload
from projects.alphahunter.analysis.ticker.ticker_report_renderer import _build_score_stack, render_ticker_analysis_html


def _payload(tmp_path: Path) -> dict[str, object]:
    payload: dict[str, object] = {
        "generated_at": "2026-06-05T16:00:00Z",
        "input": "MRVL",
        "request": {"include_charts": False},
        "ticker_resolution": {
            "resolved_symbol": "MRVL",
            "company_name": "Marvell Technology, Inc.",
            "exchange": "NASDAQ",
            "sector": "Technology",
            "industry": "Semiconductors",
        },
        "quote": {
            "current_price": 100.0,
            "day_change": 1.2,
            "day_change_percent": 1.21,
            "quote_provider": "fixture",
            "quote_freshness": "fresh",
            "quote_timestamp": "2026-06-05T15:59:00Z",
            "market_cap": 1_000_000_000,
        },
        "ohlcv_summary": {"provider": "fixture", "bar_count": 220, "freshness_status": "fresh", "last_bar_date": "2026-06-05"},
        "technical_indicators": {"price_above_sma20": True, "price_above_sma50": True, "price_above_sma200": True, "sma50_above_sma200": True, "rsi_14": 58, "macd_histogram": 1.2, "atr_14": 3.1},
        "volume_analysis": {"relative_volume": 1.4, "volume_confirmation_label": "volume expansion"},
        "momentum_analysis": {"momentum_label": "constructive", "rsi_14": 58, "macd_histogram": 1.2, "roc_20d": 5.1},
        "relative_strength": {"relative_strength_label": "strong"},
        "fibonacci": {"context": "above 61.8% retracement"},
        "setup_plan": {
            "plan_status": "complete",
            "setup_type": "continuation",
            "readiness_status": "Entry Zone Active",
            "current_price": 100.0,
            "ideal_entry_low": 98.0,
            "ideal_entry_high": 102.0,
            "target_1": 112.0,
            "target_2": 121.0,
            "invalidation_level": 94.0,
            "tactical_invalidation": 94.0,
            "structural_invalidation": 90.0,
            "reward_risk_from_entry": 2.2,
            "reward_risk_from_current": 2.0,
            "reward_risk_basis": "tactical_stop",
            "plan_source": "fixture setup engine",
            "activation_trigger": "entry zone active with volume confirmation",
            "volume_confirmation_label": "volume expansion",
            "relative_strength_label": "strong",
            "risk_action_impact": "Sandbox preview still requires execution-fill validation.",
            "stop_realism_label": "Tactical stop available",
            "invalidation_distance_pct": 6.0,
            "invalidation_type": "tactical",
        },
        "fundamentals": {
            "status": "available",
            "provider": "fixture",
            "freshness": "provider_latest",
            "market_cap": 1_000_000_000,
            "enterprise_value": 1_200_000_000,
            "total_cash": 300_000_000,
            "total_debt": 100_000_000,
            "gross_margin": 0.55,
            "operating_margin": 0.22,
            "net_margin": 0.18,
            "revenue_growth": 0.2,
            "eps_growth": 0.15,
            "forward_pe": 25,
            "price_to_sales": 7.5,
            "free_cash_flow": 80_000_000,
            "beta": 1.1,
        },
        "fundamental_grade": {
            "growth_grade": "B",
            "profitability_grade": "B",
            "valuation_grade": "C",
            "balance_sheet_grade": "A",
            "cash_flow_grade": "A",
            "composite_fundamental_grade": "B",
            "status": "available",
        },
        "analyst_forecasts": {
            "status": "available",
            "provider": "fixture",
            "freshness": "provider_latest",
            "rating_consensus": "buy",
            "average_price_target": 120,
            "high_price_target": 140,
            "low_price_target": 90,
            "upside_downside_to_average_pct": 20,
            "number_of_analysts": 22,
        },
        "ownership_profile": {
            "status": "available",
            "provider": "fixture",
            "freshness": "provider_latest",
            "insider_ownership_pct": 3.1,
            "institutional_ownership_pct": 78.4,
            "short_interest": 1_200_000,
        },
        "peer_comparison": {
            "status": "reference_only",
            "provider": "local_peer_map",
            "freshness": "reference_only",
            "peer_source": "same industry/sector local fallback",
            "peers": [{"peer_ticker": "AVGO", "company": "Unavailable", "price_change": "Unavailable", "market_cap": "Unavailable", "valuation": "Unavailable", "revenue_growth": "Unavailable", "profitability": "Unavailable", "technical_trend": "Unavailable", "relative_strength": "Unavailable", "analyst_consensus": "Unavailable", "qavorel_score": "Not analyzed in this run"}],
        },
        "news_catalyst": {
            "status": "checked",
            "provider": "fixture",
            "latest_news_checked": True,
            "news_gate_status": "passed",
            "positive_count": 1,
            "mixed_count": 1,
            "negative_count": 0,
            "severe_negative_count": 0,
            "news_impact_on_view": "Positive catalyst tone present.",
            "top_headlines": [{"headline": "MRVL wins new AI infrastructure contract", "source": "Fixture News", "published_at": "2026-06-05T14:00:00Z", "sentiment_label": "positive", "classifier_reason": "fixture positive catalyst"}],
        },
        "earnings_event": {"next_earnings_date": "2026-08-20", "report_time": "afterhours", "earnings_risk_label": "manual review required", "provider": "fixture"},
        "market_sentiment": {"market_regime_label": "Constructive", "market_sentiment_score": 42, "data_freshness": "fresh"},
        "sector_sentiment": {"sector_regime_label": "Sector Supportive", "sector_sentiment_score": 38, "sector_etf": "XLK", "data_freshness": "fresh"},
        "sentiment_evidence": {"sentiment_gate_status": "passed", "sentiment_gate_reason": "constructive market and supportive sector"},
        "qavorel_grades": {
            "Technical Grade": "A",
            "Momentum Grade": "B",
            "Volume Grade": "B",
            "Relative Strength Grade": "A",
            "Market/Sector Alignment Grade": "B",
            "Catalyst Grade": "B",
            "Risk/Reward Grade": "B",
            "Fundamental Snapshot Grade": "B",
            "Valuation Grade": "C",
            "Overall Qavorel View": "Bullish",
        },
        "verdict": {
            "overall_label": "Bullish",
            "trend_view": "Bullish",
            "setup_action": "Setup review - entry conditions active",
            "execution_readiness": "research-ready; execution still requires separate final gates",
            "reason_summary": "Bullish trend context with active setup.",
            "bullish_case": ["Price is above key moving averages."],
            "bearish_case": ["Primary risk is setup failure."],
            "what_would_change_view": ["Lose invalidation level."],
        },
        "decision_semantics": {
            "trend_view": "Bullish",
            "trade_action": "Setup review - entry conditions active",
            "execution_readiness": "research-ready; execution still requires separate final gates",
            "primary_timeframe": "swing",
            "stop_framework": {"tactical_stop": {"level": 94.0}, "structural_invalidation": {"level": 90.0}},
            "reward_risk_framework": {"displayed_rr": 2.0, "displayed_rr_basis": "tactical_stop", "rr_to_target_1_tactical": 2.0},
            "event_reaction": {"post_event_risk_label": "moderate"},
            "volatility_profile": {"volatility_risk_label": "Normal Volatility"},
            "precision_policy": {"price_decimals": 2, "percent_decimals": 2},
            "reason_summary": "Bullish trend context.",
        },
        "source_confidence": {
            "quote": {"provider": "fixture", "freshness": "fresh", "timestamp": "2026-06-05T15:59:00Z"},
            "ohlcv": {"provider": "fixture", "last_bar_date": "2026-06-05", "bar_count": 220},
            "news": {"provider": "fixture", "status": "checked", "gate_impact": "passed"},
            "fundamentals": {"provider": "fixture", "status": "available"},
            "market_sector": {"provider": "fixture", "market_freshness": "fresh", "sector_freshness": "fresh"},
            "charts": {"generated": False},
        },
        "safety_status": {"research_only": True, "production_live_orders_placed": 0},
        "broker_preview_called": False,
        "broker_place_called": False,
    }
    payload["ticker_validation_status"] = {
        "ticker": "MRVL",
        "generated_at": payload["generated_at"],
        "validation_status": "passed",
        "fatal_errors": [],
        "warnings": [],
        "missing_inputs": [],
        "stale_inputs": [],
        "calculation_errors": [],
        "non_meaningful_metrics": [],
        "first_failed_rule": None,
        "first_failed_rule_reason": None,
        "can_feed_scanner": True,
        "can_feed_execution_fill": True,
        "manual_review_required": False,
        "validation_summary": "Validation passed.",
        "reward_risk_validation": {
            "status": "passed",
            "displayed_rr": 2.0,
            "recomputed_displayed_rr": 2.0,
            "displayed_rr_basis": "tactical_stop",
            "setup_variant_rr_table": [],
            "calculation_errors": [],
        },
    }
    payload["qavorel_score_stack"] = _build_score_stack(payload)
    html = render_ticker_analysis_html(payload)
    html_path = tmp_path / "latest_ticker_analysis.html"
    html_path.write_text(html, encoding="utf-8")
    payload["output_paths"] = {"html": str(html_path)}
    payload["execution_readiness_detail"] = {
        "execution_readiness": "research-ready; execution still requires separate final gates",
        "research_only": True,
        "sandbox_review_possible": True,
        "production_preview_possible": False,
        "live_locked": True,
    }
    return payload


def test_ticker_page_renders_full_research_layout(tmp_path: Path):
    html = render_ticker_analysis_html(_payload(tmp_path))
    for text in [
        "Overview",
        "Qavorel Verdict",
        "Chart &amp; Technicals",
        "Setup Plan",
        "Analyst Forecasts",
        "Financials / Valuation",
        "News &amp; Catalysts",
        "Earnings / Event Risk",
        "Market &amp; Sector Sentiment",
        "Ownership / Insider / Institutional",
        "Bulls vs Bears",
        "Peer Comparison",
        "Execution Readiness",
        "Source Confidence",
    ]:
        assert text in html
    assert "Qavorel Score Stack" in html
    assert "TipRanks" not in html
    assert "Smart Score" not in html


def test_ticker_page_news_is_not_shallow_passed_label(tmp_path: Path):
    html = render_ticker_analysis_html(_payload(tmp_path))
    assert "News: passed" not in html
    assert "Positive Catalyst" in html
    assert "Fixture News" in html


def test_ticker_page_quality_passes_full_layout(tmp_path: Path):
    payload = _payload(tmp_path)
    quality = quality_payload(payload)
    assert quality["status"] in {"passed", "passed_with_warnings"}
    assert not quality["failures"]


def test_unavailable_analyst_and_ownership_render_cleanly(tmp_path: Path):
    payload = _payload(tmp_path)
    payload["analyst_forecasts"] = {"status": "unavailable", "provider": "fixture", "freshness": "unavailable", "unavailable_reason": "fixture missing analyst data"}
    payload["ownership_profile"] = {"status": "unavailable", "provider": "fixture", "freshness": "unavailable", "unavailable_reason": "fixture missing ownership data"}
    payload["qavorel_score_stack"] = _build_score_stack(payload)
    html = render_ticker_analysis_html(payload)
    assert "fixture missing analyst data" in html
    assert "fixture missing ownership data" in html
    assert "Average Price Target" in html


def test_execution_section_routes_to_sandbox_preview_without_place_control(tmp_path: Path):
    html = render_ticker_analysis_html(_payload(tmp_path)).lower()
    assert "sandbox-preview-5" in html
    assert "place order" not in html
    assert "production place" not in html
