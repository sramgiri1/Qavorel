from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_validation import build_ticker_validation_status


def test_validation_status_catches_stale_event_and_rr_mismatch():
    payload = {
        "generated_at": "2026-06-06T12:00:00Z",
        "input": "AXGN",
        "ticker_resolution": {"resolved_symbol": "AXGN"},
        "quote": {"current_price": 42.8},
        "setup_plan": {
            "plan_status": "complete",
            "current_price": 42.8,
            "ideal_entry_low": 40.66,
            "ideal_entry_high": 42.75,
            "target_1": 47.9,
            "target_2": 50.5,
            "tactical_invalidation": 39.25,
            "structural_invalidation": 30.0,
            "breakout_trigger": 46.0,
            "activation_trigger": "watch pullback into 40.66-42.73 or breakout above 46.02",
            "reward_risk_from_current": 0.4,
            "reward_risk_basis": "tactical_stop",
        },
        "earnings_event": {"next_earnings_date": "2026-04-28", "provider_returned_date": "2026-04-28"},
        "fundamentals": {"status": "available", "non_meaningful_metrics": ["peg"], "valuation_display_labels": {"peg": "n/m"}, "debt_to_equity": 8.432, "debt_to_equity_unit": "ratio"},
        "peer_comparison": {"status": "unavailable"},
        "analyst_forecasts": {"status": "unavailable"},
        "ownership_profile": {"status": "unavailable"},
        "sentiment_evidence": {"ticker_vs_sector_relative_strength": "unavailable"},
    }
    status = build_ticker_validation_status(payload)
    assert status.validation_status == "failed"
    assert status.first_failed_rule == "reward_risk_mismatch"
    assert "next_earnings_date" in status.stale_inputs
    assert status.can_feed_scanner is True
    assert status.can_feed_execution_fill is False
    assert status.manual_review_required is True
