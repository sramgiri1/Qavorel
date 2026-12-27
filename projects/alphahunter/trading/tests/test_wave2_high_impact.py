from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from io import BytesIO

import pytest

from projects.alphahunter.backtesting.strategy_validation.entry_fill_simulator import simulate_entry_fill
from projects.alphahunter.backtesting.strategy_validation.exit_rule_simulator import simulate_exit
from projects.alphahunter.backtesting.strategy_validation.walk_forward_replay import replay_trading_rules
from projects.alphahunter.broker.broker_errors import BrokerHTTPError, BrokerOrderError
from projects.alphahunter.broker.etrade.etrade_client_order_ids import build_run_unique_client_order_id
from projects.alphahunter.broker.etrade.etrade_config import DEFAULT_ETRADE_CONFIG
from projects.alphahunter.broker.etrade.etrade_http import ETradeHttpClient
from projects.alphahunter.broker.etrade.etrade_order_payloads import build_equity_limit_order_payload, order_fingerprint
from projects.alphahunter.broker.etrade.etrade_orders import find_order_by_client_order_id, place_order
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket, ETradeResponse
from projects.alphahunter.nightly.backtest.bias_checks import run_bias_checks
from projects.alphahunter.nightly.signal_calibration.outcome_lag import freeze_backtest_summary, lag_outcome_context
from projects.alphahunter.trading.canonical_execution_pipeline import CANONICAL_STAGES, environment_sizing_mode
from projects.alphahunter.trading.event_risk import days_until_event, parse_event_date
from projects.alphahunter.trading.live_trade_guard import run_live_guard
from projects.alphahunter.trading.market_calendar import trading_date, trading_date_iso
from projects.alphahunter.trading.risk_position_sizing import size_position
from projects.alphahunter.trading.same_day_exit_guard import can_exit_position
from projects.alphahunter.trading.sandbox_paper_ticket_builder import build_sandbox_paper_ticket
from projects.alphahunter.trading.stale_report_gate import assert_report_actionable, is_stale_report, mark_payload_stale
from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG
from projects.alphahunter.trading.trade_eligibility import evaluate_trade_candidate
from projects.alphahunter.trading.trade_ticket_builder import build_trade_ticket
from projects.alphahunter.trading.trade_types import TradeCandidate, TradeLifecycleState
from projects.alphahunter.trading.tests.test_sandbox_paper_pipeline import ready_candidate
from projects.alphahunter.trading.tests.test_trade_guardrails import complete_pick


def test_canonical_pipeline_stages_are_shared():
    assert CANONICAL_STAGES == (
        "candidate",
        "execution_fill",
        "quote_refresh",
        "news_sentiment",
        "risk_account_check",
    )
    assert environment_sizing_mode("sandbox") == "risk_per_trade"
    assert environment_sizing_mode("production_preview_only") == "preview_one_share"


def test_plan_date_anchor_never_fills_index_zero_or_plan_session():
    plan = {
        "ideal_entry_low": 99,
        "ideal_entry_high": 101,
        "plan_timestamp": "2026-01-02T21:00:00Z",
        "slippage_bps": 0,
    }
    bars = [
        {"date": "2026-01-01", "open": 100, "low": 99, "high": 102},
        {"date": "2026-01-02", "open": 100, "low": 99, "high": 102},
        {"date": "2026-01-03", "open": 103, "low": 100, "high": 104},
    ]
    fill = simulate_entry_fill(plan, bars)
    assert fill["filled"] is True
    assert fill["fill_index"] == 2
    assert fill["fill_date"] == "2026-01-03"
    assert fill["fill_index"] != 0


def test_gap_aware_target_and_invalidation_fills_and_costs():
    plan = {"target_1": 105, "target_2": 110, "invalidation_level": 95, "ideal_entry_mid": 100}
    bars = [
        {"date": "2026-01-03", "open": 100, "low": 99, "high": 101},
        {"date": "2026-01-04", "open": 93, "low": 92, "high": 96},
    ]
    exit_result = simulate_exit(plan, bars, start_index=0, slippage_bps=10, commission_per_trade=1.0, entry_price=100)
    assert exit_result["completed"] is True
    assert exit_result["outcome"] == "invalidation"
    assert exit_result["raw_exit_price"] == 93
    assert exit_result["exit_price"] < 93
    assert exit_result["commission"] == 1.0


def test_walk_forward_replay_applies_ready_gate_limit_and_costs():
    session = {
        "date": "2026-01-02",
        "top_setups": [
            complete_pick(
                ticker="AAPL",
                readiness_badge="Ready Now",
                ready_to_enter=True,
                latest_news_checked=True,
                news_gate_status="passed",
                catalyst_action="allow_sandbox",
                target_1=110,
                target_2=118,
                invalidation=94,
                plan_timestamp="2026-01-02",
            )
        ],
        "bars_by_ticker": {
            "AAPL": [
                {"date": "2026-01-02", "open": 100, "low": 99, "high": 101},
                {"date": "2026-01-03", "open": 100, "low": 99.5, "high": 101.5},
                {"date": "2026-01-06", "open": 111, "low": 109, "high": 112},
            ]
        },
    }
    result = replay_trading_rules([session], config={"slippage_bps": 5, "transaction_cost": 0.0})
    assert result["mode"] == "walk_forward_replay"
    assert "limit_entry" in result["rules"]
    assert result["trade_count"] + result["blocked_count"] >= 1


def test_phase10_missing_price_does_not_walk_forward():
    from pathlib import Path
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backtesting"))
    from portfolio_accounting import handle_missing_price, next_session_date, session_open_price

    history = {
        "TEST": [
            {"date": "2023-01-31", "close": 20.0, "open": 19.5},
            {"date": "2023-02-28", "close": 22.0, "open": 21.0},
        ]
    }
    assert handle_missing_price("TEST", "2023-02-01", history) == (None, None)
    assert next_session_date("2023-01-31", ["2023-01-31", "2023-02-28"]) == "2023-02-28"
    assert session_open_price("TEST", "2023-02-28", history) == 21.0


def test_nightly_bias_warns_only_when_pit_universe_absent():
    config = {"sample_size": {"minimum_completed_candidates": 1}, "benchmark": {"enabled": False}}
    absent = run_bias_checks([{"ticker": "AAA", "selection_date": "2026-05-30", "selection_price": 10, "data_quality": 0.8}], [{"completed_candidate_count": 2, "windows": {}}], config, True)
    assert "potential_survivorship_bias" in absent
    present = run_bias_checks(
        [{"ticker": "AAA", "selection_date": "2026-05-30", "selection_price": 10, "data_quality": 0.8, "universe_as_of": "2026-05-30"}],
        [{"completed_candidate_count": 2, "windows": {}}],
        config,
        True,
    )
    assert "potential_survivorship_bias" not in present


def test_calibration_lags_same_night_outcomes_and_freezes_summaries():
    as_of = "2026-06-10"
    leaked = lag_outcome_context({"current_return": 0.2, "updated_at": "2026-06-10", "weak_outcome": False}, as_of=as_of)
    assert "current_return" not in leaked
    assert leaked["outcome_lag_applied"] is True
    kept = lag_outcome_context({"current_return": 0.05, "updated_at": "2026-06-08"}, as_of=as_of)
    assert kept["current_return"] == 0.05
    frozen_a = freeze_backtest_summary(
        {"summaries_by_ticker": {"AAA": {"best_strategy_5d": "top_10"}, "BBB": {"best_strategy_5d": "other"}}, "best_strategy_5d": "global"},
        ticker="AAA",
        as_of=as_of,
    )
    frozen_b = freeze_backtest_summary(
        {"summaries_by_ticker": {"AAA": {"best_strategy_5d": "top_10"}, "BBB": {"best_strategy_5d": "other"}}, "best_strategy_5d": "global"},
        ticker="BBB",
        as_of=as_of,
    )
    assert frozen_a["best_strategy_5d"] == "top_10"
    assert frozen_b["best_strategy_5d"] == "other"
    assert frozen_a["shared_global_summary"] is False


def test_risk_based_sizing_uses_stop_distance_and_caps():
    sized = size_position(entry_price=100, invalidation=90, account_equity=50_000, risk_per_trade_pct=0.01, max_single_order_notional=500)
    assert sized["raw_quantity"] == 50
    assert sized["quantity"] == 5
    assert "max_single_order_notional" in sized["clipped_by"]
    ticket = build_sandbox_paper_ticket(ready_candidate(), run_id="RUN", source_section="S&P 500 Ready Setup")
    assert ticket.quantity_mode == "risk_per_trade"
    assert ticket.quantity != 10 or ticket.quantity_mode == "risk_per_trade"
    live = build_trade_ticket(
        TradeCandidate(ticker="AAPL", current_price=100.0, ideal_entry_high=100.0, invalidation_level=94.0),
        DEFAULT_TRADE_CONFIG,
        account_equity=50_000,
    )
    assert live.quantity >= 1
    assert live.notional <= 500.01


def test_event_risk_parses_real_earnings_dates_and_concentration():
    assert parse_event_date("January 15, 2026").isoformat() == "2026-01-15"
    pick = complete_pick(earnings_date=(trading_date() + timedelta(days=1)).isoformat(), event_risk_label="No known event risk")
    result = evaluate_trade_candidate(pick, DEFAULT_TRADE_CONFIG)
    assert not result.eligible
    assert "blocked_event_risk_within_days" in result.failed
    concentrated = evaluate_trade_candidate(
        complete_pick(sector="Technology"),
        DEFAULT_TRADE_CONFIG,
        current_positions=[{"ticker": "AAPL", "market_value": 3000, "sector": "Technology", "quantity": 30}],
        account_equity=5000,
    )
    assert not concentrated.eligible
    assert "max_symbol_concentration" in concentrated.failed or "max_symbol_position_notional" in concentrated.failed


def test_same_day_exit_uses_new_york_trading_date(monkeypatch):
    ny_today = trading_date_iso()
    state = TradeLifecycleState(ticker="AAPL", entry_date=ny_today)
    ok, errors = can_exit_position(state, config=DEFAULT_TRADE_CONFIG)
    assert not ok
    assert "same_day_exit_blocked" in errors
    utc_tomorrowish = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    if utc_tomorrowish != ny_today:
        ok_other, _ = can_exit_position(TradeLifecycleState(ticker="AAPL", entry_date=utc_tomorrowish), today=ny_today, config=DEFAULT_TRADE_CONFIG)
        assert ok_other


def test_stale_report_blocks_ticket_generation():
    stale = mark_payload_stale({"sections": []}, reason="scanner failed")
    assert is_stale_report(stale)
    with pytest.raises(BrokerOrderError, match="non-actionable"):
        assert_report_actionable(stale)
    with pytest.raises(BrokerOrderError):
        build_sandbox_paper_ticket(ready_candidate(stale_report=True, actionable=False), run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)


class _FakeResponse:
    def __init__(self, status=200, body=b"{}"):
        self.status = status
        self._body = body
        self.headers = {}

    def read(self):
        return self._body


def test_http_get_retries_429_with_backoff(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_KEY", "key")
    monkeypatch.setenv("ALPHAHUNTER_ETRADE_CONSUMER_SECRET", "secret")
    calls = {"n": 0}
    sleeps = []

    def opener(request):
        calls["n"] += 1
        if calls["n"] < 3:
            raise HTTPError(request.full_url, 429, "rate", hdrs=None, fp=BytesIO(b"slow down"))
        return _FakeResponse(200, b'{"ok": true}')

    client = ETradeHttpClient({"environment": "sandbox", "http_max_attempts": 4, "http_backoff_base_seconds": 0.01}, opener=opener, sleeper=lambda seconds: sleeps.append(seconds))
    response = client.request("GET", "/v1/accounts/list")
    assert response.data["ok"] is True
    assert calls["n"] == 3
    assert sleeps


def test_place_order_recovers_by_client_order_id_after_timeout(tmp_path, monkeypatch):
    monkeypatch.setattr("projects.alphahunter.broker.etrade.etrade_client_order_ids.DEFAULT_STORE_PATH", tmp_path / "ids.json")
    ticket = ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=100, client_order_id="QVAAPLB01TEST", run_id="run-1")
    cfg = {**DEFAULT_ETRADE_CONFIG, "environment": "sandbox", "allow_sandbox_place": True, "kill_switch_enabled": False}

    class TimeoutThenFound:
        def __init__(self):
            self.place_calls = 0

        def request(self, method, path, **kwargs):
            if method == "GET" and path.endswith("/orders"):
                if self.place_calls:
                    return ETradeResponse(status_code=200, data={"OrdersResponse": {"Order": [{"clientOrderId": "QVAAPLB01TEST", "orderId": "OID9"}]}})
                return ETradeResponse(status_code=200, data={"OrdersResponse": {"Order": []}})
            if path.endswith("/place.json"):
                self.place_calls += 1
                raise BrokerHTTPError("E*TRADE HTTP 504: timeout", status_code=504)
            return ETradeResponse(status_code=200, data={})

    placed = place_order(TimeoutThenFound(), "acct", ticket, preview_id="123", preview_fingerprint=order_fingerprint(ticket), config=cfg)
    assert placed["orderId"] == "OID9"


def test_run_unique_client_order_id_differs_across_runs_and_fits_etrade():
    first = build_run_unique_client_order_id(run_id="run-a", ticker="AAPL", side="BUY", attempt=1)
    second = build_run_unique_client_order_id(run_id="run-b", ticker="AAPL", side="BUY", attempt=1)
    third = build_run_unique_client_order_id(run_id="run-a", ticker="AAPL", side="BUY", attempt=2)
    assert first != second
    assert first != third
    assert first.isalnum() and len(first) <= 20
    payload = build_equity_limit_order_payload("acct", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=10, run_id="run-a"))
    client_id = payload["PreviewOrderRequest"]["clientOrderId"]
    assert client_id.isalnum() and len(client_id) <= 20
    same_ticket_other_day = build_equity_limit_order_payload("acct", ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=10, run_id="run-b"))
    assert same_ticket_other_day["PreviewOrderRequest"]["clientOrderId"] != client_id


def test_policy_docs_separate_research_and_broker_execution():
    risk = Path("projects/alphahunter/risk_policy.md").read_text(encoding="utf-8")
    mission = Path("projects/alphahunter/mission.md").read_text(encoding="utf-8")
    assert "Read-only research policy" in risk
    assert "Gated E*TRADE broker execution policy" in risk
    assert "E*TRADE broker layer" in mission
    assert "must never execute trades, never promise returns" not in risk


def test_live_guard_records_canonical_stages(monkeypatch):
    candidate = complete_pick(
        readiness_badge="Ready Now",
        ready_to_enter=True,
        latest_news_checked=True,
        news_gate_status="passed",
        catalyst_action="allow_sandbox",
        target_1=110.0,
        target_2=118.0,
        quote_provider="etrade",
        quote_realtime_status="realtime",
        quote_fetched_at="2099-01-01T00:00:00Z",
        quote_timestamp="2099-01-01T00:00:00Z",
        quote_age_seconds=1,
        quote_validation_status="passed",
        invalidation_level=94.0,
    )
    monkeypatch.setattr(
        "projects.alphahunter.trading.live_trade_guard.run_execution_fill",
        lambda *args, **kwargs: type(
            "Fill",
            (),
            {
                "tickets_for_broker": [type("T", (), {"to_dict": lambda self: candidate})()],
                "terminal_status": "filled",
                "to_dict": lambda self: {"terminal_status": "filled"},
            },
        )(),
    )
    result = run_live_guard(
        dry_run=True,
        from_latest_top_picks=True,
        candidates=[{"row": candidate}],
        quote_validator=lambda candidates, config: None,
        news_validator=lambda candidates, config: None,
        account_snapshot={"positions": [], "open_orders": [], "buying_power": 5000, "account_value": 5000, "errors": []},
    )
    assert result["canonical_stages"] == list(CANONICAL_STAGES)
    assert result["status"] == "dry_run_passed"
