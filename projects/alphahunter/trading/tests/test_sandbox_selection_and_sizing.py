import json
from pathlib import Path

from projects.alphahunter.trading.execution_fill.execution_candidate_loader import (
    candidate_rows_from_digest_payload,
    filter_candidates_for_sections,
    order_candidates,
)
from projects.alphahunter.trading.execution_fill.execution_candidate_producers import build_default_candidate_producers, producer_order_names
from projects.alphahunter.trading.sandbox_paper_ticket_builder import build_sandbox_paper_ticket
from projects.alphahunter.broker.broker_errors import BrokerOrderError


def _ready(ticker: str) -> dict:
    return {
        "ticker": ticker,
        "company_name": ticker,
        "signal": "BUY",
        "readiness_badge": "Ready Now",
        "ready_to_enter": True,
        "plan_status": "Entry Zone Active",
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_high": 101.0,
        "target_1": 110.0,
        "target_2": 118.0,
        "invalidation": 94.0,
        "rr_from_current_price_to_target_2": 3.0,
        "latest_news_checked": True,
        "news_gate_status": "passed",
        "catalyst_action": "allow_sandbox",
        "plan_geometry_status": "valid",
    }


def test_structured_setups_rank_ahead_of_movers():
    payload = {
        "sections": [
            {"section_id": "sp500_movers", "items": [_ready("MOVER")]},
            {"section_id": "sp500_top5", "items": [_ready("SETUP")]},
            {"section_id": "emerging_leaders", "items": [_ready("EMERG")]},
        ]
    }
    rows = order_candidates(candidate_rows_from_digest_payload(payload), selection_mode="live-first")
    tickers = [item["row"]["ticker"] for item in rows]
    assert tickers.index("SETUP") < tickers.index("MOVER")
    assert tickers.index("EMERG") < tickers.index("MOVER")
    producers = producer_order_names(build_default_candidate_producers([], selection_mode="live-first"))
    assert producers.index("fresh_quote_refreshed_setup") < producers.index("live_quote_computed_mover")
    assert producers.index("fresh_emerging_ranked") < producers.index("live_quote_computed_mover")


def test_sandbox_sections_block_unrequested_and_unscored_pools():
    payload = {
        "sections": [
            {"section_id": "sp500_top5", "items": [_ready("SETUP")]},
            {"section_id": "emerging_leaders", "items": [_ready("EMERG")]},
            {"section_id": "research_plans", "items": [_ready("MKT")]},
        ]
    }
    rows = candidate_rows_from_digest_payload(payload, selected_sections={"sp500"})
    assert [item["row"]["ticker"] for item in rows] == ["SETUP"]
    mixed = rows + [
        {"source_section": "Core Watchlist", "source_pool": "core_watchlist", "row": {"ticker": "RAW"}},
        {"source_section": "Emerging Ready Entry", "source_pool": "fresh_emerging_ranked", "row": {"ticker": "EMERG"}},
    ]
    filtered = filter_candidates_for_sections(mixed, {"sp500"})
    assert [item["row"]["ticker"] for item in filtered] == ["SETUP"]
    producers = producer_order_names(
        build_default_candidate_producers([], selection_mode="live-first", selected_sections={"sp500"})
    )
    assert "fresh_emerging_ranked" not in producers
    assert "core_watchlist" not in producers
    assert "latest_artifact_only" not in producers
    assert "fresh_quote_refreshed_setup" in producers


def test_partial_batch_default_and_cumulative_daily_caps():
    config = {
        "limits": {
            "max_single_order_notional": 500,
            "max_daily_order_notional": 1000,
            "max_new_positions_per_day": 2,
            "sandbox_max_new_positions_per_day": 2,
            "max_symbol_position_notional": 1000,
            "risk_per_trade_pct": 0.01,
            "account_equity_fallback": 50000,
        }
    }
    first = build_sandbox_paper_ticket(_ready("AAA"), run_id="RUN", source_section="S&P 500 Ready Setup", config=config, daily_notional_used=0, new_positions_today=0)
    second = build_sandbox_paper_ticket(
        _ready("BBB"),
        run_id="RUN",
        source_section="S&P 500 Ready Setup",
        config=config,
        daily_notional_used=first.position_notional,
        new_positions_today=1,
    )
    assert first.quantity_mode == "risk_per_trade"
    assert first.position_notional <= 500
    assert first.position_notional + second.position_notional <= 1000.01
    try:
        build_sandbox_paper_ticket(
            _ready("CCC"),
            run_id="RUN",
            source_section="S&P 500 Ready Setup",
            config=config,
            daily_notional_used=first.position_notional + second.position_notional,
            new_positions_today=2,
        )
        raise AssertionError("expected daily position cap")
    except BrokerOrderError as exc:
        assert "max_new_positions_per_day" in str(exc) or "max_daily_order_notional" in str(exc)


def test_explicit_quantity_override_is_honored():
    ticket = build_sandbox_paper_ticket(_ready("AAA"), run_id="RUN", source_section="S&P 500 Ready Setup", quantity=3)
    assert ticket.quantity == 3
    assert ticket.quantity_mode == "fixed_override"
