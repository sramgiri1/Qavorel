from datetime import datetime, timedelta, timezone

import pytest

from projects.alphahunter.broker.broker_errors import BrokerSafetyError
from projects.alphahunter.broker.etrade.etrade_config import DEFAULT_ETRADE_CONFIG
from projects.alphahunter.broker.etrade.etrade_order_payloads import order_fingerprint
from projects.alphahunter.broker.etrade.etrade_orders import assert_place_environment, place_order
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket, ETradeResponse
from projects.alphahunter.trading.live_readiness import live_lock_status, run_live_readiness_check
from projects.alphahunter.trading.live_trade_guard import run_live_guard
from projects.alphahunter.trading.order_fill_poller import parse_order_fill, poll_order_fill
from projects.alphahunter.trading.position_reconciliation import reconcile_positions
from projects.alphahunter.trading.quote_freshness import classify_quote_freshness, order_quote_blockers
from projects.alphahunter.trading.risk_halt import evaluate_risk_halt, runtime_kill_switch_tripped, trip_kill_switch
from projects.alphahunter.trading.trade_eligibility import evaluate_trade_candidate
from projects.alphahunter.trading.trade_risk_limits import check_trade_risk_limits
from projects.alphahunter.trading.trade_ticket_builder import build_trade_ticket
from projects.alphahunter.trading.trade_types import TradeCandidate
from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG


class FakePlaceClient:
    def __init__(self):
        self.calls = []

    def request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        if path.endswith("/preview.json"):
            return ETradeResponse(status_code=200, data={"PreviewIds": [{"previewId": "P1"}]})
        if path.endswith("/place.json"):
            return ETradeResponse(status_code=200, data={"PlaceOrderResponse": {"OrderIds": [{"orderId": "O1"}]}})
        if "/orders/" in path:
            return ETradeResponse(status_code=200, data={"status": "EXECUTED", "filledQuantity": 1, "averageExecutionPrice": 100.0, "orderId": "O1"})
        if path.endswith("/portfolio"):
            return ETradeResponse(status_code=200, data={"PortfolioResponse": {"AccountPortfolio": [{"Position": []}]}})
        if path.endswith("/orders"):
            return ETradeResponse(status_code=200, data={"OrdersResponse": {"Order": []}})
        if path.endswith("/balance"):
            return ETradeResponse(status_code=200, data={"Computed": {"cashBuyingPower": 5000, "totalAccountValue": 5000}})
        return ETradeResponse(status_code=200, data={})


def _fresh_quote_fields():
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {
        "quote_provider": "etrade",
        "quote_realtime_status": "realtime",
        "quote_freshness_status": "fresh",
        "quote_fetched_at": now,
        "quote_timestamp": now,
        "quote_age_seconds": 0.5,
        "max_quote_age_seconds": 30,
        "quote_validation_status": "passed",
        "quote_validation_required": True,
        "require_realtime_quotes": True,
    }


def ready_live_candidate(**overrides):
    row = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "source_universe": "sp500_top_picks",
        "source_section": "S&P 500 Ready Setup",
        "signal": "BUY",
        "setup_quality_score": 91,
        "complete_research_setup": True,
        "plan_geometry_status": "valid",
        "readiness_badge": "Ready Now",
        "ready_to_enter": True,
        "plan_status": "Entry Zone Active",
        "current_price": 100.0,
        "ideal_entry_low": 98.0,
        "ideal_entry_high": 101.0,
        "entry_low": 98.0,
        "entry_high": 101.0,
        "target_1": 110.0,
        "target_2": 118.0,
        "invalidation": 94.0,
        "invalidation_level": 94.0,
        "rr_from_current_price_to_target_2": 2.0,
        "atr_check_label": "Realistic",
        "atr_check": "Realistic",
        "volume_confirmation_label": "Positive",
        "volume_confirmation": "Positive",
        "relative_strength_label": "Outperforming",
        "relative_strength": "Outperforming",
        "latest_news_checked": True,
        "news_gate_status": "passed",
        "catalyst_action": "allow_sandbox",
        "event_risk_label": "No known event risk",
    }
    row.update(_fresh_quote_fields())
    row.update(overrides)
    return row


def test_place_order_rejects_mixed_and_mismatched_environment():
    ticket = ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=100)
    mixed = {**DEFAULT_ETRADE_CONFIG, "environment": "production", "allow_live_place": True, "allow_sandbox_place": True, "kill_switch_enabled": False}
    with pytest.raises(BrokerSafetyError, match="Mixed placement"):
        assert_place_environment(mixed)
    sandbox_on_prod = {**DEFAULT_ETRADE_CONFIG, "environment": "production", "allow_sandbox_place": True, "allow_live_place": False, "kill_switch_enabled": False}
    with pytest.raises(BrokerSafetyError):
        place_order(FakePlaceClient(), "acct", ticket, preview_id="123", preview_fingerprint=order_fingerprint(ticket), config=sandbox_on_prod)
    live_on_sandbox = {**DEFAULT_ETRADE_CONFIG, "environment": "sandbox", "allow_live_place": True, "allow_sandbox_place": False, "kill_switch_enabled": False}
    with pytest.raises(BrokerSafetyError):
        place_order(FakePlaceClient(), "acct", ticket, preview_id="123", preview_fingerprint=order_fingerprint(ticket), config=live_on_sandbox)


def test_place_order_allows_sandbox_only_in_sandbox():
    ticket = ETradeOrderTicket(symbol="AAPL", quantity=1, limit_price=100)
    cfg = {**DEFAULT_ETRADE_CONFIG, "environment": "sandbox", "allow_sandbox_place": True, "kill_switch_enabled": False}
    placed = place_order(FakePlaceClient(), "acct", ticket, preview_id="123", preview_fingerprint=order_fingerprint(ticket), config=cfg)
    assert placed["PlaceOrderResponse"]["OrderIds"][0]["orderId"] == "O1"


def test_risk_limits_enforce_daily_symbol_and_sector_caps():
    ticket = build_trade_ticket(TradeCandidate(ticker="AAPL", current_price=100.0, ideal_entry_low=98, ideal_entry_high=100, invalidation_level=94.0), DEFAULT_TRADE_CONFIG)
    assert not check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG, daily_notional_used=900).passed
    assert not check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG, new_positions_today=1).passed
    assert not check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG, symbol_position_notional=600).passed
    assert not check_trade_risk_limits(ticket, DEFAULT_TRADE_CONFIG, sector_exposure_increase=0.2).passed


def test_event_risk_within_days_blocks_candidate():
    earnings = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    result = evaluate_trade_candidate(
        {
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
            "earnings_date": earnings,
        },
        DEFAULT_TRADE_CONFIG,
    )
    assert not result.eligible
    assert "blocked_event_risk_within_days" in result.failed


def test_quote_freshness_uses_timestamps_and_blocks_stale_or_delayed():
    stale = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    classified = classify_quote_freshness(fetched_at=stale, realtime_status="realtime", provider="etrade", max_age_seconds=30)
    assert classified["quote_freshness_status"] == "stale"
    assert classified["quote_age_seconds"] > 30
    blockers = order_quote_blockers(
        {
            "quote_provider": "yfinance",
            "quote_realtime_status": "delayed",
            "quote_fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    assert "delayed_quote_not_allowed_for_order_pricing" in blockers


def test_fill_poller_records_partial_and_filled_quantities():
    filled = parse_order_fill({"status": "EXECUTED", "filledQuantity": 5, "averageExecutionPrice": 101.5, "orderedQuantity": 5})
    assert filled["fill_status"] == "filled"
    assert filled["filled_quantity"] == 5
    partial = parse_order_fill({"status": "OPEN", "filledQuantity": 2, "averageExecutionPrice": 101.5, "orderedQuantity": 5})
    assert partial["fill_status"] == "partial"
    polled = poll_order_fill(FakePlaceClient(), "acct", "O1", requested_quantity=1, sleep_seconds=0)
    assert polled["fill_status"] == "filled"


def test_reconciliation_detects_ledger_broker_mismatch():
    report = reconcile_positions(
        ledger_positions=[{"ticker": "AAPL", "net_quantity": 10}],
        broker_positions=[{"ticker": "AAPL", "quantity": 4}],
    )
    assert report["matched"] is False
    assert report["mismatches"][0]["ticker"] == "AAPL"


def test_risk_halt_trips_kill_switch_on_daily_loss(tmp_path, monkeypatch):
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.OUT", tmp_path)
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.KILL_SWITCH_PATH", tmp_path / "runtime_kill_switch.json")
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.EQUITY_STATE_PATH", tmp_path / "equity_state.json")
    evaluate_risk_halt(equity=1000, config={"limits": {"max_daily_loss_notional": 50, "max_drawdown_pct": 0.5}})
    result = evaluate_risk_halt(equity=900, config={"limits": {"max_daily_loss_notional": 50, "max_drawdown_pct": 0.5}})
    assert result["halted"] is True
    assert runtime_kill_switch_tripped()
    trip_kill_switch("manual")
    assert runtime_kill_switch_tripped()


def test_live_guard_uses_execution_fill_and_account_checks(monkeypatch):
    candidate = ready_live_candidate()
    monkeypatch.setattr(
        "projects.alphahunter.trading.live_trade_guard.run_execution_fill",
        lambda *args, **kwargs: type(
            "Fill",
            (),
            {
                "tickets_for_broker": [type("T", (), {"to_dict": lambda self: candidate, "ticker": "AAPL", "quantity": 1, "limit_price": 100.0})()],
                "terminal_status": "filled",
                "to_dict": lambda self: {"terminal_status": "filled"},
            },
        )(),
    )
    result = run_live_guard(
        dry_run=True,
        candidates=[{"row": candidate, "source_section": "S&P 500 Ready Setup"}],
        quote_validator=lambda candidates, config: None,
        news_validator=lambda candidates, config: None,
        account_snapshot={"positions": [], "open_orders": [], "buying_power": 5000, "account_value": 5000, "errors": []},
    )
    assert result["status"] == "dry_run_passed"
    assert result["tickets"]
    blocked = run_live_guard(
        dry_run=True,
        candidates=[{"row": candidate, "source_section": "S&P 500 Ready Setup"}],
        quote_validator=lambda candidates, config: None,
        news_validator=lambda candidates, config: None,
        account_snapshot={"positions": [{"ticker": "AAPL", "quantity": 1}], "open_orders": [], "buying_power": 5000, "account_value": 5000, "errors": []},
    )
    assert blocked["status"] == "blocked"


def test_live_readiness_fails_when_live_place_unlocked(monkeypatch, tmp_path):
    monkeypatch.setattr("projects.alphahunter.trading.live_readiness.OUT", tmp_path)
    monkeypatch.setattr("projects.alphahunter.trading.live_readiness.run_profile_doctor", lambda: {"warnings": []})
    monkeypatch.setattr(
        "projects.alphahunter.trading.live_readiness.run_profile_preflight",
        lambda **kwargs: {
            "status": "passed",
            "production_token_status": {"present": True, "expired_after_midnight": False},
            "production_account_id_key_status": {"present": True},
            "errors": [],
        },
    )
    monkeypatch.setattr(
        "projects.alphahunter.trading.live_readiness.live_lock_status",
        lambda config=None: {
            "production_place_disabled": False,
            "live_trading_locked": False,
            "live_place_reachable": True,
            "kill_switch_enabled": False,
        },
    )
    result = run_live_readiness_check()
    assert result["ready_for_live_canary"] is False
    assert result["live_trading_locked"] is False
    assert any("unlocked" in item.lower() or "enabled" in item.lower() for item in result["blockers"])


def test_live_lock_status_defaults_locked():
    status = live_lock_status({"enabled": False, "allow_live_place": False, "environment": "sandbox", "kill_switch_enabled": True})
    assert status["production_place_disabled"] is True
    assert status["live_trading_locked"] is True
