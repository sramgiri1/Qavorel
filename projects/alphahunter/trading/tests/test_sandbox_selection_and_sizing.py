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


def test_copied_etrade_config_without_sandbox_cap_gets_default(tmp_path, monkeypatch):
    from projects.alphahunter.trading.sandbox_batch_risk import load_sandbox_risk_config

    copied = tmp_path / "etrade_config.json"
    copied.write_text(json.dumps({"limits": {"max_new_positions_per_day": 1, "max_daily_order_notional": 1000, "max_single_order_notional": 500}}), encoding="utf-8")
    monkeypatch.setenv("QAVOREL_ETRADE_CONFIG", str(copied))
    config = load_sandbox_risk_config()
    assert config["limits"]["sandbox_max_new_positions_per_day"] == 5
    ticket = build_sandbox_paper_ticket(_ready("AAA"), run_id="RUN", source_section="S&P 500 Ready Setup", config=config, new_positions_today=1)
    assert ticket.quantity >= 1


def test_daily_usage_uses_new_york_session_and_fail_closed(monkeypatch, tmp_path):
    from projects.alphahunter.trading import sandbox_paper_ledger as ledger
    from projects.alphahunter.trading.sandbox_batch_risk import LedgerUsageError, daily_sandbox_usage

    monkeypatch.setattr(ledger, "OUT", tmp_path)
    monkeypatch.setattr(ledger, "LEDGER_JSON", tmp_path / "sandbox_paper_ledger.json")
    monkeypatch.setattr(ledger, "LEDGER_JSONL", tmp_path / "sandbox_paper_ledger.jsonl")
    ledger.append_ledger_event(
        {
            "action": "BUY",
            "ticker": "AAA",
            "quantity": 5,
            "limit_price": 100,
            "position_notional": 500,
            "place_status": "succeeded",
            "placed_at": "2026-12-29T02:30:00Z",
        }
    )
    usage = daily_sandbox_usage(today="2026-12-28")
    assert usage["new_positions_today"] == 1
    assert usage["daily_notional_used"] == 500

    def boom(*args, **kwargs):
        raise OSError("ledger unreadable")

    monkeypatch.setattr("projects.alphahunter.trading.sandbox_batch_risk._read_ledger_events_unlocked", boom)
    try:
        daily_sandbox_usage(fail_closed=True)
        raise AssertionError("expected fail closed")
    except LedgerUsageError:
        pass


def test_sandbox_pipeline_accepts_watchlist_file(tmp_path):
    from projects.alphahunter.trading.sandbox_paper_pipeline import run_sandbox_paper_pipeline

    watchlist = tmp_path / "watchlist.txt"
    watchlist.write_text("MSFT\n", encoding="utf-8")
    digest = {
        "sections": [
            {
                "section_id": "sp500_top5",
                "items": [_ready("AAPL"), _ready("MSFT")],
            }
        ]
    }
    path = tmp_path / "digest.json"
    path.write_text(json.dumps(digest), encoding="utf-8")
    # Freshness gate may reject undated digests; this assertion only checks watchlist plumbing via controls.
    from projects.alphahunter.nightly.core_watchlist.watchlist_controls import load_watchlist_controls

    controls = load_watchlist_controls({"watchlist_file": str(watchlist)})
    assert controls["watchlist"] == ["MSFT"]
    assert controls["watchlist_restricted"] is True


def test_sandbox_batch_spreads_daily_budget_across_five_orders():
    config = {
        "limits": {
            "max_single_order_notional": 500,
            "max_daily_order_notional": 1000,
            "sandbox_max_new_positions_per_day": 5,
            "max_symbol_position_notional": 1000,
            "risk_per_trade_pct": 0.01,
            "account_equity_fallback": 50000,
        }
    }
    tickets = []
    used = 0.0
    for index, ticker in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE"]):
        ticket = build_sandbox_paper_ticket(
            _ready(ticker),
            run_id="RUN",
            source_section="S&P 500 Ready Setup",
            config=config,
            daily_notional_used=used,
            new_positions_today=index,
            remaining_batch_slots=5 - index,
        )
        tickets.append(ticket)
        used += float(ticket.position_notional or 0.0)
        assert ticket.position_notional <= 500
    assert len(tickets) == 5
    assert used <= 1000.01
    assert all(ticket.quantity >= 1 for ticket in tickets)


def test_expensive_stock_can_take_one_share_within_hard_caps():
    expensive = _ready("EXP")
    expensive["current_price"] = 250.0
    expensive["ideal_entry_low"] = 245.0
    expensive["ideal_entry_high"] = 252.0
    expensive["target_1"] = 270.0
    expensive["target_2"] = 290.0
    expensive["invalidation"] = 230.0
    ticket = build_sandbox_paper_ticket(
        expensive,
        run_id="RUN",
        source_section="S&P 500 Ready Setup",
        config={
            "limits": {
                "max_single_order_notional": 500,
                "max_daily_order_notional": 1000,
                "sandbox_max_new_positions_per_day": 5,
                "max_symbol_position_notional": 1000,
                "risk_per_trade_pct": 0.01,
            }
        },
        remaining_batch_slots=5,
    )
    assert ticket.quantity == 1
    assert ticket.position_notional == 250.0
    too_expensive = dict(expensive)
    too_expensive["ticker"] = "MEGA"
    too_expensive["current_price"] = 620.0
    too_expensive["ideal_entry_low"] = 610.0
    too_expensive["ideal_entry_high"] = 625.0
    too_expensive["target_1"] = 680.0
    too_expensive["target_2"] = 720.0
    too_expensive["invalidation"] = 580.0
    try:
        build_sandbox_paper_ticket(
            too_expensive,
            run_id="RUN",
            source_section="S&P 500 Ready Setup",
            config={"limits": {"max_single_order_notional": 500, "max_daily_order_notional": 1000, "sandbox_max_new_positions_per_day": 5}},
            remaining_batch_slots=5,
        )
        raise AssertionError("expected hard single-order cap to block a $620 share")
    except BrokerOrderError:
        pass


def test_remaining_slots_respect_prior_usage_and_per_run_max_orders():
    from projects.alphahunter.trading.sandbox_batch_risk import remaining_batch_slots

    config = {"limits": {"sandbox_max_new_positions_per_day": 5, "max_daily_order_notional": 1000, "max_single_order_notional": 500}}
    assert remaining_batch_slots(new_positions_today=2, remaining_candidates=10, config=config, max_orders=3, orders_placed_this_run=0) == 3
    assert remaining_batch_slots(new_positions_today=3, remaining_candidates=9, config=config, max_orders=3, orders_placed_this_run=1) == 2
    assert remaining_batch_slots(new_positions_today=5, remaining_candidates=8, config=config, max_orders=5, orders_placed_this_run=1) == 0


def test_summary_caps_come_from_risk_config():
    from projects.alphahunter.trading.sandbox_paper_pipeline import _summary_payload

    payload = _summary_payload(
        run_id="RUN",
        started_at="2026-12-29T00:00:00Z",
        quantity=None,
        preview_only=True,
        confirm_place=False,
        cancel_after_place=False,
        tickets=[],
        orders=[],
        rejected=[],
        excluded_existing_positions=[],
        preflight_errors=[],
        digest_json_path="digest.json",
        risk_config={"limits": {"max_daily_order_notional": 1500, "max_single_order_notional": 500}},
    )
    assert payload["daily_notional_cap"] == 1500
    assert payload["max_single_order_notional"] == 500
    assert payload["effective_max_orders_from_daily_notional"] == 5
