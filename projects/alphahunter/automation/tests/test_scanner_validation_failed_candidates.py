from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_validation import apply_validation_to_payload, build_ticker_validation_status


def test_scanner_can_show_validation_failed_candidate_as_needs_repair():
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
            "reward_risk_from_current": 0.4,
            "reward_risk_basis": "tactical_stop",
        },
        "earnings_event": {"next_earnings_date": "2026-04-28"},
        "fundamentals": {"status": "available", "debt_to_equity": 8.4, "debt_to_equity_unit": "ratio"},
    }
    status = build_ticker_validation_status(payload)
    apply_validation_to_payload(payload, status)
    assert payload["research_display_allowed"] is True
    assert payload["scanner_suppressed"] is False
    assert payload["execution_blocked_by_validation"] is True
    assert status.can_feed_scanner is True
    assert status.can_feed_execution_fill is False
