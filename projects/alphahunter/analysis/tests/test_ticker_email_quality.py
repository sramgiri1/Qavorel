from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_email_integration import build_ticker_analysis_email


def test_ticker_email_subject_body_show_validation_failed():
    payload = {
        "input": "AXGN",
        "ticker_resolution": {"resolved_symbol": "AXGN"},
        "quote": {"current_price": 42.8},
        "setup_plan": {"ideal_entry_low": 40.66, "ideal_entry_high": 42.75, "target_1": 47.9, "target_2": 50.5},
        "verdict": {"overall_label": "Neutral", "setup_action": "Validation Review"},
        "decision_semantics": {"trade_action": "Validation Review", "execution_readiness": "Research Only - validation failed", "reward_risk_framework": {}, "stop_framework": {}, "event_reaction": {}, "precision_policy": {}},
        "ticker_validation_status": {
            "validation_status": "failed",
            "first_failed_rule": "reward_risk_mismatch",
            "first_failed_rule_reason": "displayed R/R mismatch",
            "manual_review_required": True,
            "validation_summary": "Validation failed.",
        },
        "source_confidence": {"quote": {"provider": "fixture"}},
        "safety_status": {"research_only": True, "live_orders_placed": 0},
        "output_paths": {"html": "latest_ticker_analysis.html"},
    }
    contract = build_ticker_analysis_email(payload)
    assert contract.subject == "Qavorel Ticker Analysis - AXGN - Validation Failed"
    assert "Reward risk mismatch" in contract.html_body
    assert "No Orders Placed" in contract.html_body
