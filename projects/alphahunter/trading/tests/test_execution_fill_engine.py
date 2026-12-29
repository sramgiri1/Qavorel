from __future__ import annotations

from dataclasses import dataclass

import pytest

from projects.alphahunter.trading import sandbox_paper_ledger as ledger
from projects.alphahunter.trading.execution_fill.execution_candidate_loader import order_candidates
from projects.alphahunter.trading.execution_fill.execution_candidate_producers import ListExecutionCandidateProducer
from projects.alphahunter.trading.execution_fill.execution_fill_config import request_for_production_preview, request_for_sandbox
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.execution_fill.execution_fill_types import ExecutionFillRequest, ExecutionMode
from projects.alphahunter.trading.sandbox_paper_ledger import append_ledger_event


@dataclass
class FakeTicket:
    ticker: str
    quantity: int
    limit_price: float = 100.0
    source_pool: str | None = None
    selected_source_pool: str | None = None
    selected_reason: str | None = None
    why_tradeable_now: str | None = None

    def to_dict(self):
        return self.__dict__.copy()


@pytest.fixture(autouse=True)
def isolated_ledger(monkeypatch, tmp_path):
    out = tmp_path / "sandbox_paper"
    monkeypatch.setattr(ledger, "OUT", out)
    monkeypatch.setattr(ledger, "LEDGER_JSON", out / "sandbox_paper_ledger.json")
    monkeypatch.setattr(ledger, "LEDGER_JSONL", out / "sandbox_paper_ledger.jsonl")
    monkeypatch.setattr(ledger, "POSITIONS_JSON", out / "sandbox_paper_positions.json")
    monkeypatch.setattr(ledger, "POSITIONS_HTML", out / "sandbox_paper_positions.html")
    monkeypatch.setattr(ledger, "LATEST_ORDERS_JSON", out / "latest_sandbox_paper_orders.json")
    return out


def test_execution_fill_continues_after_rejected_candidate():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    result = run_execution_fill(req, [_candidate("BAD"), _candidate("GOOD")], ticket_builder=_builder_rejecting_bad, write_outputs=False)
    assert result.terminal_status == "filled"
    assert result.execution_ticket_count == 1
    assert result.tickets_for_broker[0].ticker == "GOOD"
    assert result.rejections[0]["ticker"] == "BAD"


def test_existing_holdings_are_excluded_before_quote_validation():
    append_ledger_event(_buy_event("AAPL"))
    seen = []

    def quote_validator(candidates, config):
        seen.extend((item["row"]["ticker"] for item in candidates))

    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=True,
    )
    result = run_execution_fill(req, [_candidate("AAPL"), _candidate("MSFT")], quote_validator=quote_validator, ticket_builder=_builder, write_outputs=False)
    assert seen == ["MSFT"]
    assert result.skipped_existing_holdings[0]["ticker"] == "AAPL"
    assert result.tickets_for_broker[0].ticker == "MSFT"


def test_partial_execution_batch_is_released_by_default():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=2,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    result = run_execution_fill(req, [], producers=[_producer("static", ["GOOD"], "fresh_quote_refreshed_setup")], ticket_builder=_builder, write_outputs=False)
    assert result.terminal_status == "exhausted_all_candidate_producers"
    assert result.search_terminal_status == "exhausted_all_candidate_producers"
    assert result.placement_release_status == "released_partial_batch_by_explicit_override"
    assert result.execution_built_count == 1
    assert result.execution_ticket_count == 1


def test_partial_execution_batch_can_require_full_batch():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=2,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
        allow_partial_execution_batch=False,
    )
    result = run_execution_fill(req, [], producers=[_producer("static", ["GOOD"], "fresh_quote_refreshed_setup")], ticket_builder=_builder, write_outputs=False)
    assert result.placement_release_status == "blocked_partial_batch"
    assert result.execution_ticket_count == 0


def test_partial_execution_batch_can_be_explicitly_allowed():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=2,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
        allow_partial_execution_batch=True,
    )
    result = run_execution_fill(req, [], producers=[_producer("static", ["GOOD"], "fresh_quote_refreshed_setup")], ticket_builder=_builder, write_outputs=False)
    assert result.terminal_status == "exhausted_all_candidate_producers"
    assert result.placement_release_status == "released_partial_batch_by_explicit_override"
    assert result.execution_ticket_count == 1


def test_production_preview_request_preserves_quantity_one():
    req = request_for_production_preview(run_id="RUN", profile_name="prod-preview-1")
    result = run_execution_fill(req, [_candidate("AAPL")], ticket_builder=_builder, write_outputs=False)
    assert result.execution_ticket_count == 1
    assert result.tickets_for_broker[0].quantity == 1


def test_live_locked_mode_creates_evidence_without_place_flags():
    req = ExecutionFillRequest(
        run_id="RUN",
        profile_name="live-canary-dry-run",
        execution_mode=ExecutionMode.LIVE_CANARY_LOCKED,
        target_ticket_count=1,
        quantity=1,
        broker_environment="production_live_locked",
        preview_only=True,
        place_allowed=False,
        production_place_allowed=False,
        live_place_allowed=False,
    )
    result = run_execution_fill(req, [_candidate("AAPL")], ticket_builder=_builder, write_outputs=False)
    assert result.execution_built_count == 1
    assert result.execution_ticket_count == 0
    assert result.placement_release_status == "blocked_live_locked"
    assert result.request.live_place_allowed is False
    assert result.evidence[0].why_tradeable_now


def test_live_first_orders_current_email_last():
    rows = [
        _candidate("OLD", source_pool="current_email_section"),
        _candidate("LIVE", source_pool="live_quote_computed_mover"),
    ]
    ordered = order_candidates(rows, selection_mode="live-first")
    assert ordered[0]["row"]["ticker"] == "LIVE"


def test_status_separates_search_terminal_from_placement_release():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=2,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    result = run_execution_fill(req, [], producers=[_producer("static", ["GOOD"], "fresh_quote_refreshed_setup")], ticket_builder=_builder, write_outputs=False)
    payload = result.to_dict()
    assert payload["search_terminal_status"] == "exhausted_all_candidate_producers"
    assert payload["placement_release_status"] == "released_partial_batch_by_explicit_override"
    assert payload["terminal_status"] != "partially_filled_not_allowed"


def test_engine_continues_from_static_candidates_into_expanded_producer():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=2,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    static = _producer("artifact_ready_now_candidates", ["BAD"], "artifact_ready_now_candidates")
    expanded = _producer("full_sp500_quote_computed_mover_expanded", ["GOOD1", "GOOD2"], "full_sp500_quote_computed_mover_expanded")
    result = run_execution_fill(
        req,
        [],
        producers=[static, expanded],
        ticket_builder=_builder_rejecting_bad,
        write_outputs=False,
    )
    assert result.terminal_status == "filled"
    assert [ticket.ticker for ticket in result.tickets_for_broker] == ["GOOD1", "GOOD2"]
    assert "full_sp500_quote_computed_mover_expanded" in result.producer_order_used
    stats = {item["producer_name"]: item for item in result.candidate_producers}
    assert stats["full_sp500_quote_computed_mover_expanded"]["started"] is True


def test_fill_max_total_candidates_caps_execution_attempts():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=3,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    req.max_total_candidates = 2
    result = run_execution_fill(
        req,
        [],
        producers=[_producer("expanded", ["BAD1", "BAD2", "GOOD"], "full_sp500_quote_computed_mover_expanded")],
        ticket_builder=_builder_rejecting_bad_prefix,
        write_outputs=False,
    )
    assert result.terminal_status == "max_candidates_reached"
    assert result.candidates_attempted == 2
    assert result.execution_candidate_attempt_limit == 2


def test_existing_holdings_excluded_and_replacement_search_continues():
    append_ledger_event(_buy_event("AAPL"))
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=True,
    )
    result = run_execution_fill(
        req,
        [],
        producers=[_producer("expanded", ["AAPL", "MSFT"], "full_sp500_quote_computed_mover_expanded")],
        ticket_builder=_builder,
        write_outputs=False,
    )
    assert result.terminal_status == "filled"
    assert result.skipped_existing_holdings[0]["ticker"] == "AAPL"
    assert result.tickets_for_broker[0].ticker == "MSFT"
    assert any("replacement search continued" in warning for warning in result.warnings)


def test_missing_plan_rejection_marks_repair_attempted():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    result = run_execution_fill(req, [], producers=[_producer("static", ["BAD"], "fresh_quote_refreshed_setup")], ticket_builder=_builder_missing_plan, write_outputs=False)
    assert result.evidence[0].repair_attempted is True
    assert result.rejections[0]["repair_attempted"] is True


def test_stale_news_attempts_refresh_before_rejection():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )

    def news_validator(candidates, config):
        for candidate in candidates:
            row = candidate["row"]
            row["news_refresh_attempted"] = True
            row["news_gate_status"] = "stale"
            row["news_refresh_failure_reason"] = "news_refresh_unavailable"

    result = run_execution_fill(
        req,
        [_ready_candidate("AAPL", news_gate_status="stale")],
        news_validator=news_validator,
        ticket_builder=_builder_news_block,
        write_outputs=False,
    )
    assert result.evidence[0].news_refresh_attempted is True
    assert result.evidence[0].news_refresh_failure_reason == "news_refresh_unavailable"


def test_not_active_entry_rejection_is_precise():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    row = _ready_row("AAPL")
    row.update({"current_price": 120, "ideal_entry_low": 90, "ideal_entry_high": 100})
    result = run_execution_fill(req, [{"source_section": "S&P 500", "source_pool": "fresh_quote_refreshed_setup", "source_type": "fresh_quote_refreshed_setup", "row": row}], ticket_builder=_builder_not_active, write_outputs=False)
    assert "price_above_entry_zone_wait_for_pullback" in result.rejections[0]["reason"]


def _candidate(ticker, source_pool="fresh_quote_refreshed_setup"):
    return {"source_section": "S&P 500 Ready Setup", "source_pool": source_pool, "source_type": source_pool, "row": {"ticker": ticker}}


def _ready_candidate(ticker, source_pool="fresh_quote_refreshed_setup", news_gate_status="passed"):
    return {"source_section": "S&P 500 Ready Setup", "source_pool": source_pool, "source_type": source_pool, "row": _ready_row(ticker, news_gate_status=news_gate_status)}


def _ready_row(ticker, news_gate_status="passed"):
    return {
        "ticker": ticker,
        "current_price": 100,
        "ideal_entry_low": 95,
        "ideal_entry_high": 105,
        "target_1": 115,
        "target_2": 125,
        "invalidation_level": 90,
        "readiness_badge": "Entry Zone Active",
        "latest_news_checked": True,
        "news_gate_status": news_gate_status,
    }


def _builder(row, run_id, source_section, quantity, account_id_key_source):
    return FakeTicket(ticker=row["ticker"], quantity=quantity)


def _builder_rejecting_bad(row, run_id, source_section, quantity, account_id_key_source):
    if row["ticker"] == "BAD":
        raise ValueError("outside_entry_zone")
    return _builder(row, run_id, source_section, quantity, account_id_key_source)


def _builder_rejecting_bad_prefix(row, run_id, source_section, quantity, account_id_key_source):
    if row["ticker"].startswith("BAD"):
        raise ValueError("outside_entry_zone")
    return _builder(row, run_id, source_section, quantity, account_id_key_source)


def _builder_missing_plan(row, run_id, source_section, quantity, account_id_key_source):
    raise ValueError("missing_entry_zone; missing_target_1; missing_target_2; missing_invalidation; plan_repair_needed")


def _builder_news_block(row, run_id, source_section, quantity, account_id_key_source):
    raise ValueError("news_gate_stale")


def _builder_not_active(row, run_id, source_section, quantity, account_id_key_source):
    raise ValueError("not_active_entry_status")


def _producer(name, tickers, source_pool):
    return ListExecutionCandidateProducer(
        name=name,
        source_pool=source_pool,
        source_type=source_pool,
        source_section="Expanded",
        rows=[{"ticker": ticker} for ticker in tickers],
    )


def _buy_event(ticker):
    return {
        "qavorel_order_id": f"local-{ticker}",
        "environment": "sandbox",
        "action": "BUY",
        "ticker": ticker,
        "quantity": 10,
        "limit_price": 100.0,
        "preview_status": "succeeded",
        "place_status": "succeeded",
        "fill_status": "filled",
        "filled_quantity": 10,
        "average_fill_price": 100.0,
        "cancel_status": "not_requested",
    }
