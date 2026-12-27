from projects.alphahunter.trading.market_calendar import trading_date

import pytest

from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.trading.emergency_exit_policy import validate_emergency_exit
from projects.alphahunter.trading.live_trade_guard import guard_status, run_live_guard
from projects.alphahunter.trading.same_day_exit_guard import can_exit_position
from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG
from projects.alphahunter.trading.trade_eligibility import evaluate_trade_candidate
from projects.alphahunter.trading.trade_risk_limits import check_trade_risk_limits
from projects.alphahunter.trading.trade_ticket_builder import build_trade_ticket
from projects.alphahunter.trading.trade_types import EmergencyExitRequest, TradeCandidate, TradeLifecycleState


def complete_pick(**overrides):
    row = {
        "ticker": "AAPL",
        "source_universe": "sp500_top_picks",
        "complete_research_setup": True,
        "plan_geometry_status": "valid",
        "setup_quality_score": 91,
        "signal": "BUY",
        "atr_check_label": "Realistic",
        "volume_confirmation_label": "Positive",
        "relative_strength_label": "Outperforming",
        "rr_from_current_price_to_target_2": 2.0,
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_high": 101.0,
        "invalidation_level": 94.0,
        "event_risk_label": "No known event risk",
    }
    row.update(overrides)
    return row


def test_live_trade_guard_status_safe_defaults():
    status = guard_status()
    assert status["broker_enabled"] is False
    assert status["live_placement"] == "disabled"
    assert status["kill_switch"] == "enabled"
    assert status["same_day_exits"] == "blocked"
    assert status["market_orders"] == "blocked"
    assert status["options"] == "blocked"


def test_trade_eligibility_accepts_high_quality_buy_and_rejects_movers():
    result = evaluate_trade_candidate(complete_pick(), DEFAULT_TRADE_CONFIG)
    assert result.eligible
    mover = complete_pick(source_universe="sp500_top_movers")
    assert not evaluate_trade_candidate(mover, DEFAULT_TRADE_CONFIG).eligible


def test_trade_eligibility_rejects_incomplete_invalid_weak_inputs():
    assert not evaluate_trade_candidate(complete_pick(complete_research_setup=False), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(plan_geometry_status="invalid"), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(atr_check_label="Too Wide"), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(volume_confirmation_label="Weak"), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(relative_strength_label="Benchmark unavailable"), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(rr_from_current_price_to_target_2=0.8), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(ticker="AAPL"), DEFAULT_TRADE_CONFIG, existing_positions=["AAPL"]).eligible
    assert not evaluate_trade_candidate(complete_pick(ticker="AAPL"), DEFAULT_TRADE_CONFIG, open_orders=["AAPL"]).eligible


def test_exceptional_watch_can_pass_only_at_high_quality():
    assert evaluate_trade_candidate(complete_pick(signal="WATCH", setup_quality_score=92), DEFAULT_TRADE_CONFIG).eligible
    assert not evaluate_trade_candidate(complete_pick(signal="WATCH", setup_quality_score=85), DEFAULT_TRADE_CONFIG).eligible


def test_ticket_builder_and_risk_limits_enforce_notional():
    candidate = TradeCandidate(ticker="AAPL", current_price=100.0, ideal_entry_low=98, ideal_entry_high=100, invalidation_level=94.0)
    ticket = build_trade_ticket(candidate, DEFAULT_TRADE_CONFIG)
    assert ticket.quantity == 5
    assert ticket.order_type == "LIMIT"
    assert check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG).passed
    assert not check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG, new_positions_today=1).passed


def test_same_day_exit_blocked_unless_emergency_confirmed():
    state = TradeLifecycleState(ticker="AAPL", entry_date=trading_date().isoformat())
    ok, errors = can_exit_position(state, config=DEFAULT_TRADE_CONFIG)
    assert not ok
    assert "same_day_exit_blocked" in errors
    request = EmergencyExitRequest(ticker="AAPL", reason_code="wrong_symbol", manual_confirmation="CONFIRM EMERGENCY EXIT AAPL wrong_symbol")
    ok, errors = can_exit_position(state, emergency_request=request, config=DEFAULT_TRADE_CONFIG)
    assert ok
    bad_request = EmergencyExitRequest(ticker="AAPL", reason_code="wrong_symbol", manual_confirmation="")
    assert not validate_emergency_exit(bad_request, DEFAULT_TRADE_CONFIG)[0]


def test_live_guard_dry_run_uses_latest_top_picks_without_placing(monkeypatch):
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
    assert result["status"] == "dry_run_passed"
    assert result["tickets"]

def test_live_guard_place_live_blocked_by_default(monkeypatch):
    result = run_live_guard(place_live=True, from_latest_top_picks=True, manual_confirmation="CONFIRM LIVE LIMIT BUY AAPL 5 @ 100.00")
    assert result["status"] == "blocked"
    assert result["errors"]

