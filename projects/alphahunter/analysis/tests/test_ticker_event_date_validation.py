from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_event_date_validation import apply_event_date_validation, validate_ticker_event_date


def test_stale_next_earnings_date_classified_as_recent_last_earnings():
    result = validate_ticker_event_date({"next_earnings_date": "2026-04-28"}, generated_at="2026-06-06T12:00:00Z")
    assert result.event_data_status == "stale_provider_date"
    assert result.next_earnings_date is None
    assert result.recent_earnings_date == "2026-04-28"
    assert result.event_gate_blocks_execution is False


def test_axgn_april_28_provider_date_becomes_recent_earnings_date():
    event = apply_event_date_validation({"next_earnings_date": "2026-04-28", "provider": "fixture"}, generated_at="2026-06-06T12:00:00Z")
    assert event["next_earnings_date"] is None
    assert event["recent_earnings_date"] == "2026-04-28"
    assert "Provider stale date 2026-04-28" in event["earnings_risk_label"]


def test_future_event_blocks_when_no_hold_through_enabled():
    result = validate_ticker_event_date({"next_earnings_date": "2026-06-08"}, generated_at="2026-06-06T12:00:00Z")
    assert result.next_earnings_date == "2026-06-08"
    assert result.event_gate_blocks_execution is True
