import json
from datetime import date

import pytest

from projects.alphahunter.data import earnings_calendar as ec
from projects.alphahunter.data.earnings_calendar_normalizer import normalize_nasdaq_events
from projects.alphahunter.data.earnings_calendar_types import EarningsEvent, EarningsSourceResult


def test_parse_earnings_date_handles_today_tomorrow_and_iso():
    today = date(2026, 6, 2)
    assert ec.parse_earnings_date("today", today=today) == date(2026, 6, 2)
    assert ec.parse_earnings_date("tomorrow", today=today) == date(2026, 6, 3)
    assert ec.parse_earnings_date("2026-06-04", today=today) == date(2026, 6, 4)


def test_parse_earnings_date_rejects_invalid_value():
    with pytest.raises(ValueError):
        ec.parse_earnings_date("next week")


def test_session_filter_keeps_requested_sessions():
    events = [
        EarningsEvent("AAA", "AAA", date(2026, 6, 3), "premarket"),
        EarningsEvent("BBB", "BBB", date(2026, 6, 3), "afterhours"),
        EarningsEvent("CCC", "CCC", date(2026, 6, 3), "unknown"),
    ]
    assert [event.ticker for event in ec.filter_events_by_session(events, "premarket")] == ["AAA"]
    assert [event.ticker for event in ec.filter_events_by_session(events, "afterhours")] == ["BBB"]
    assert [event.ticker for event in ec.filter_events_by_session(events, "unknown")] == ["CCC"]
    assert len(ec.filter_events_by_session(events, "all")) == 3


def test_nasdaq_adapter_normalizes_mocked_response():
    payload = {
        "data": {
            "rows": [
                {
                    "symbol": "AAPL",
                    "name": "Apple Inc.",
                    "reportDate": "2026-06-03",
                    "time": "After Market Close",
                    "epsForecast": "$1.25",
                    "revenueForecast": "100,000",
                }
            ]
        }
    }
    events = normalize_nasdaq_events(payload, date(2026, 6, 3), source_url="https://example.test")
    assert len(events) == 1
    assert events[0].ticker == "AAPL"
    assert events[0].report_time == "afterhours"
    assert events[0].eps_estimate == 1.25
    assert events[0].revenue_estimate == 100000


def test_liquidity_filters_block_low_price_missing_quote_and_wide_spread():
    events = [
        EarningsEvent("LOWP", "Low Price", date(2026, 6, 10), "afterhours"),
        EarningsEvent("MISS", "Missing Quote", date(2026, 6, 10), "afterhours"),
        EarningsEvent("WIDE", "Wide Spread", date(2026, 6, 10), "afterhours"),
    ]

    def quote_lookup(ticker):
        return {
            "LOWP": {"current_price": 3.0, "average_volume": 10_000_000},
            "MISS": None,
            "WIDE": {"current_price": 20.0, "average_volume": 10_000_000, "bid": 19.0, "ask": 20.0},
        }[ticker]

    rows = ec.build_earnings_candidates(
        events,
        min_price=5,
        min_dollar_volume=10_000_000,
        max_spread_bps=100,
        no_hold_through_event=True,
        risk_mode="conservative",
        analysis_only=True,
        allow_sandbox_paper=False,
        quote_lookup=quote_lookup,
    )
    actions = {row["ticker"]: row["final_action"] for row in rows}
    assert actions["LOWP"] == "blocked_low_price"
    assert actions["MISS"] == "blocked_missing_quote"
    assert actions["WIDE"] == "blocked_wide_spread"
    lowp = next(row for row in rows if row["ticker"] == "LOWP")
    assert lowp["eligible_for_news_check"] is False
    assert lowp["eligible_for_setup_engine"] is False
    assert lowp["setup_score"] is None
    assert lowp["setup_score_source"] == "not evaluated"
    assert lowp["news_check_status"] == "not_checked_early_block"
    assert lowp["news_gate_status"] == "not_checked_early_block"


def test_no_hold_through_blocks_tomorrow_premarket_and_unknown_conservative(monkeypatch):
    class FixedDatetime:
        @classmethod
        def now(cls, tz=None):
            from datetime import datetime

            return datetime(2026, 6, 2, tzinfo=tz)

    monkeypatch.setattr(ec, "datetime", FixedDatetime)
    events = [
        EarningsEvent("PRE", "Premarket", date(2026, 6, 3), "premarket"),
        EarningsEvent("UNK", "Unknown", date(2026, 6, 3), "unknown"),
    ]
    rows = ec.build_earnings_candidates(
        events,
        min_price=5,
        min_dollar_volume=10_000_000,
        max_spread_bps=None,
        no_hold_through_event=True,
        risk_mode="conservative",
        analysis_only=True,
        allow_sandbox_paper=False,
        quote_lookup=lambda ticker: {"current_price": 25.0, "average_volume": 1_000_000},
    )
    assert {row["ticker"]: row["final_action"] for row in rows} == {
        "PRE": "blocked_hold_through_event",
        "UNK": "blocked_hold_through_event",
    }


def test_afterhours_candidate_is_analysis_only_without_sandbox_override():
    rows = ec.build_earnings_candidates(
        [EarningsEvent("AFT", "Afterhours", date(2026, 6, 10), "afterhours")],
        min_price=5,
        min_dollar_volume=10_000_000,
        max_spread_bps=None,
        no_hold_through_event=True,
        risk_mode="conservative",
        analysis_only=True,
        allow_sandbox_paper=False,
        quote_lookup=lambda ticker: {"current_price": 25.0, "average_volume": 1_000_000},
    )
    assert rows[0]["final_action"] == "analysis_only"
    assert rows[0]["ready_to_enter"] is False


def test_summary_counts_include_early_news_skips_and_not_evaluated():
    events = [
        EarningsEvent("LOWP", "Low Price", date(2026, 6, 10), "afterhours"),
        EarningsEvent("AFT", "Afterhours", date(2026, 6, 10), "afterhours"),
    ]
    rows = ec.build_earnings_candidates(
        events,
        min_price=5,
        min_dollar_volume=10_000_000,
        max_spread_bps=None,
        no_hold_through_event=True,
        risk_mode="conservative",
        analysis_only=True,
        allow_sandbox_paper=False,
        quote_lookup=lambda ticker: {"current_price": 3.0, "average_volume": 10_000_000} if ticker == "LOWP" else {"current_price": 25.0, "average_volume": 1_000_000},
    )
    counts = ec.build_earnings_summary_counts(events=events, candidates=rows)
    assert counts["low_price_blocked"] == 1
    assert counts["news_skipped_early_block"] == 1
    assert counts["not_evaluated_count"] == 1
    assert counts["fallback_analysis_count"] == 1


def test_severe_negative_requires_headline_and_source_evidence():
    missing = ec.finalize_earnings_candidate_fields(
        [
            {
                "ticker": "BAD",
                "final_action": "analysis_only",
                "catalyst_risk_label": "Severe Negative Catalyst",
                "news_gate_status": "blocked",
                "severe_negative_count": 1,
            }
        ]
    )[0]
    assert missing["catalyst_risk_label"] == "News classification incomplete - manual review required"
    assert missing["news_gate_status"] == "warning"
    assert missing["manual_review_required"] is True

    supported = ec.finalize_earnings_candidate_fields(
        [
            {
                "ticker": "BAD",
                "final_action": "analysis_only",
                "catalyst_risk_label": "Severe Negative Catalyst",
                "news_gate_status": "blocked",
                "severe_negative_count": 1,
                "top_headlines": [{"headline": "BAD faces SEC investigation", "source": "Reuters", "published_at": "2026-06-03T12:00:00Z"}],
            }
        ]
    )[0]
    assert supported["final_action"] == "blocked_news_severe_negative"
    assert supported["bucket"] == "blocked_news_severe_negative"
    assert supported["severe_negative_evidence"]["source"] == "Reuters"


def test_fmp_fallback_is_used_when_nasdaq_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(ec, "OUT", tmp_path)
    monkeypatch.setattr(ec, "RAW_NASDAQ_JSON", tmp_path / "latest_earnings_raw_nasdaq.json")
    monkeypatch.setattr(ec, "RAW_NASDAQ_HTML", tmp_path / "latest_earnings_raw_nasdaq.html")
    monkeypatch.setattr(ec, "NORMALIZED_JSON", tmp_path / "latest_earnings_normalized.json")

    def fail_nasdaq(*args, **kwargs):
        return EarningsSourceResult("nasdaq", False, errors=["nasdaq failed"])

    def ok_fmp(target_date, **kwargs):
        return EarningsSourceResult("fmp", True, events=[EarningsEvent("FMP", "FMP Inc.", target_date, "unknown")])

    monkeypatch.setattr(ec, "fetch_nasdaq_earnings", fail_nasdaq)
    monkeypatch.setattr(ec, "fetch_fmp_earnings", ok_fmp)
    result = ec.load_earnings_events_for_date(date(2026, 6, 3), max_fmp_calls=1)
    assert result.success is True
    assert result.source == "fmp"
    assert result.events[0].ticker == "FMP"
    payload = json.loads((tmp_path / "latest_earnings_normalized.json").read_text())
    assert payload["source"] == "fmp"


def test_local_cache_source_does_not_call_live_sources(monkeypatch, tmp_path):
    monkeypatch.setattr(ec, "OUT", tmp_path)
    monkeypatch.setattr(ec, "NORMALIZED_JSON", tmp_path / "latest_earnings_normalized.json")
    (tmp_path / "latest_earnings_normalized.json").write_text(
        json.dumps(
            {
                "target_date": "2026-06-03",
                "source": "nasdaq",
                "events": [
                    {
                        "ticker": "CACHE",
                        "company_name": "Cache Inc.",
                        "report_date": "2026-06-03",
                        "report_time": "afterhours",
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(ec, "fetch_nasdaq_earnings", lambda *args, **kwargs: pytest.fail("nasdaq should not be called"))
    result = ec.load_earnings_events_for_date(date(2026, 6, 3), source="local-cache", provider_mode="live")
    assert result.source == "local-cache"
    assert result.events[0].ticker == "CACHE"

    result = ec.load_earnings_events_for_date(date(2026, 6, 3), source="nasdaq", provider_mode="cache-first")
    assert result.source == "local-cache"
    assert result.events[0].ticker == "CACHE"
