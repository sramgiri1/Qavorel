import json
from pathlib import Path

import pytest

from projects.alphahunter.broker.broker_errors import BrokerOrderError
from projects.alphahunter.broker import broker_audit as audit_mod
from projects.alphahunter.broker.etrade.etrade_types import ETradeResponse, OAuthToken
from projects.alphahunter.trading import sandbox_paper_email as email_mod
from projects.alphahunter.trading import sandbox_paper_ledger as ledger
from projects.alphahunter.trading import sandbox_paper_list as list_mod
from projects.alphahunter.trading import sandbox_learning_report as learning_mod
from projects.alphahunter.trading import sandbox_outcome_tracker as outcome_mod
from projects.alphahunter.trading import sandbox_paper_pipeline as pipeline_mod
from projects.alphahunter.trading import sandbox_portfolio_attribution as attribution_mod
from projects.alphahunter.trading import sandbox_paper_sell as sell_mod
from projects.alphahunter.nightly.setup_repair.plan_reanchor import reanchor_plan_for_quote
from projects.alphahunter.trading.sandbox_paper_ledger import append_ledger_event, compute_positions
from projects.alphahunter.trading.sandbox_paper_sell import run_sandbox_paper_sell
from projects.alphahunter.trading.sandbox_paper_pipeline import run_sandbox_paper_pipeline
from projects.alphahunter.trading.sandbox_paper_ticket_builder import build_sandbox_paper_ticket


@pytest.fixture(autouse=True)
def isolate_risk_and_quotes(monkeypatch, tmp_path):
    risk_out = tmp_path / "risk"
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.OUT", risk_out)
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.KILL_SWITCH_PATH", risk_out / "runtime_kill_switch.json")
    monkeypatch.setattr("projects.alphahunter.trading.risk_halt.EQUITY_STATE_PATH", risk_out / "equity_state.json")
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", FakeQuoteProvider)
    monkeypatch.setattr(
        "projects.alphahunter.trading.execution_fill.execution_fill_engine.SentimentRuntime",
        lambda *args, **kwargs: type("S", (), {"attach": staticmethod(lambda row, execution_mode=None: row)})(),
        raising=False,
    )


@pytest.fixture(autouse=True)
def isolated_ledger(monkeypatch, tmp_path):
    out = tmp_path / "sandbox_paper"
    audit_out = tmp_path / "audit"
    monkeypatch.setattr(ledger, "OUT", out)
    monkeypatch.setattr(ledger, "LEDGER_JSON", out / "sandbox_paper_ledger.json")
    monkeypatch.setattr(ledger, "LEDGER_JSONL", out / "sandbox_paper_ledger.jsonl")
    monkeypatch.setattr(ledger, "POSITIONS_JSON", out / "sandbox_paper_positions.json")
    monkeypatch.setattr(ledger, "POSITIONS_HTML", out / "sandbox_paper_positions.html")
    monkeypatch.setattr(ledger, "LATEST_ORDERS_JSON", out / "latest_sandbox_paper_orders.json")
    monkeypatch.setattr(list_mod, "OUT", out)
    monkeypatch.setattr(list_mod, "ORDER_LIST_JSON", out / "latest_sandbox_order_list.json")
    monkeypatch.setattr(list_mod, "ORDER_LIST_HTML", out / "latest_sandbox_order_list.html")
    monkeypatch.setattr(list_mod, "POSITIONS_LIST_JSON", out / "latest_sandbox_positions.json")
    monkeypatch.setattr(list_mod, "POSITIONS_LIST_HTML", out / "latest_sandbox_positions.html")
    monkeypatch.setattr(sell_mod, "OUT", out)
    monkeypatch.setattr(sell_mod, "SELL_JSON", out / "latest_sandbox_sell_orders.json")
    monkeypatch.setattr(sell_mod, "SELL_HTML", out / "latest_sandbox_sell_orders.html")
    monkeypatch.setattr(sell_mod, "SELL_EMAIL_HTML", out / "latest_sandbox_sell_email.html")
    monkeypatch.setattr(pipeline_mod, "OUT", out)
    monkeypatch.setattr(attribution_mod, "OUT", out)
    monkeypatch.setattr(attribution_mod, "ATTRIBUTION_JSON", out / "latest_portfolio_attribution.json")
    monkeypatch.setattr(attribution_mod, "ATTRIBUTION_HTML", out / "latest_portfolio_attribution.html")
    monkeypatch.setattr(attribution_mod, "PERFORMANCE_JSON", out / "latest_portfolio_performance_snapshot.json")
    monkeypatch.setattr(attribution_mod, "PERFORMANCE_HTML", out / "latest_portfolio_performance_snapshot.html")
    monkeypatch.setattr(attribution_mod, "SENTIMENT_JSON", out / "latest_portfolio_sentiment_attribution.json")
    monkeypatch.setattr(attribution_mod, "SENTIMENT_HTML", out / "latest_portfolio_sentiment_attribution.html")
    monkeypatch.setattr(outcome_mod, "OUT", out)
    monkeypatch.setattr(outcome_mod, "OUTCOMES_JSON", out / "latest_sandbox_outcomes.json")
    monkeypatch.setattr(outcome_mod, "OUTCOMES_HTML", out / "latest_sandbox_outcomes.html")
    monkeypatch.setattr(learning_mod, "OUT", out)
    monkeypatch.setattr(learning_mod, "LEARNING_JSON", out / "latest_portfolio_learning_report.json")
    monkeypatch.setattr(learning_mod, "LEARNING_HTML", out / "latest_portfolio_learning_report.html")
    monkeypatch.setattr(email_mod, "OUT", out)
    monkeypatch.setattr(audit_mod, "AUDIT_DIR", audit_out)
    monkeypatch.setattr(audit_mod, "AUDIT_JSONL", audit_out / "trade_audit_events.jsonl")
    monkeypatch.setattr(audit_mod, "AUDIT_HTML", audit_out / "latest_trade_audit.html")
    return out


def ready_candidate(**overrides):
    row = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "source_section": "S&P 500 Ready Setup",
        "signal": "BUY",
        "setup_type": "Balanced Setup",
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
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Inside entry zone.",
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Outperforming",
        "price_freshness": "fresh",
        "complete_research_setup": True,
        "plan_geometry_status": "valid",
        "latest_news_checked": True,
        "news_gate_status": "passed",
        "catalyst_action": "allow_sandbox",
        "catalyst_risk_label": "Clear",
        "latest_material_headline": "No severe negative catalyst detected",
        "news_provider_used": "finnhub",
    }
    row.update(overrides)
    return row


def digest_file(tmp_path, *items):
    payload = {
        "sections": [
            {
                "section_id": "sp500_top5",
                "title": "S&P 500 Top 5 Setups",
                "items": list(items),
            }
        ]
    }
    path = tmp_path / "digest.json"
    path.write_text(json.dumps(payload))
    return path


class FakeSandboxClient:
    def __init__(self, fail_preview_for=None):
        self.calls = []
        self.fail_preview_for = set(fail_preview_for or [])

    def request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        body = kwargs.get("body") or {}
        request = body.get("PreviewOrderRequest") or body.get("PlaceOrderRequest") or {}
        order = (request.get("Order") or [{}])[0]
        instrument = (order.get("Instrument") or [{}])[0]
        symbol = (instrument.get("Product") or {}).get("symbol")
        if path.endswith("/preview.json"):
            if symbol in self.fail_preview_for:
                raise RuntimeError("preview failed")
            return ETradeResponse(status_code=200, data={"PreviewIds": [{"previewId": f"P-{symbol}"}]})
        if path.endswith("/place.json"):
            return ETradeResponse(status_code=200, data={"PlaceOrderResponse": {"OrderIds": [{"orderId": f"O-{symbol}"}]}})
        if path.endswith("/cancel.json"):
            return ETradeResponse(status_code=200, data={"CancelOrderResponse": {"orderId": "C1"}})
        if "/orders/" in path and path.endswith(".json") and method == "GET":
            order_id = path.rsplit("/", 1)[-1].replace(".json", "")
            symbol = order_id.replace("O-", "") if order_id.startswith("O-") else "AAPL"
            return ETradeResponse(
                status_code=200,
                data={"OrdersResponse": {"Order": [{"orderId": order_id, "status": "EXECUTED", "filledQuantity": 10, "averageExecutionPrice": 100.0, "symbol": symbol}]}},
            )
        if path.endswith("/portfolio"):
            positions = compute_positions()
            return ETradeResponse(
                status_code=200,
                data={"PortfolioResponse": {"AccountPortfolio": [{"Position": [{"symbol": item["ticker"], "quantity": item["net_quantity"], "pricePaid": item.get("average_buy_price")} for item in positions]}]}},
            )
        if path.endswith("/orders"):
            return ETradeResponse(status_code=200, data={"OrdersResponse": {"Order": []}})
        if path.endswith("/balance"):
            return ETradeResponse(status_code=200, data={"BalanceResponse": {"Computed": {"cashBuyingPower": 100000, "totalAccountValue": 100000}}})
        return ETradeResponse(status_code=200, data={})


class FakeQuoteProvider:
    def __init__(self, config=None):
        self.config = config or {}

    def fetch_quotes(self, symbols, **kwargs):
        return {
            "snapshots": [
                {
                    "ticker": symbol,
                    "last_price": 100.0,
                    "bid": 99.95,
                    "ask": 100.05,
                    "spread_bps": 10.0,
                    "realtime_status": "realtime",
                    "quote_freshness_status": "fresh",
                    "fetched_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                    "quote_timestamp": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                }
                for symbol in symbols
            ],
            "usage": {"etrade_quote_calls_attempted": 1},
        }


class FakeDelayedQuoteProvider(FakeQuoteProvider):
    def fetch_quotes(self, symbols, **kwargs):
        payload = super().fetch_quotes(symbols, **kwargs)
        for item in payload["snapshots"]:
            item["realtime_status"] = "delayed"
        return payload


def test_ready_now_candidate_creates_sandbox_ticket():
    ticket = build_sandbox_paper_ticket(ready_candidate(), run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert ticket.ticker == "AAPL"
    assert ticket.quantity == 5
    assert ticket.order_type == "LIMIT"
    assert ticket.order_action == "BUY"
    assert ticket.limit_price == 100.0
    assert ticket.quantity_mode == "fixed_override"
    assert ticket.requested_quantity == 5
    assert ticket.position_notional == 500.0
    assert ticket.entry_timing_label in {"Acceptable entry", "Late entry", "Ideal entry"}
    assert "simulated" in ticket.fill_assumption.lower()


def test_plan_reanchor_repairs_when_price_drift_exceeds_threshold():
    row = ready_candidate(current_price=100.0, previous_digest_current_price=100.0)
    row["final_quote_price"] = 110.0
    row["current_price"] = 110.0
    result = reanchor_plan_for_quote(row, config={"price_drift_repair_threshold_pct": 1.0})
    assert result.succeeded
    assert row["plan_source"] == "repaired_after_quote_refresh"
    assert row["ideal_entry_low"] <= 110.0 <= row["ideal_entry_high"]


def test_repair_failure_blocks_sandbox_ticket():
    row = ready_candidate(plan_repair_status="repair_failed", plan_repair_reason="missing_required_plan_fields")
    with pytest.raises(BrokerOrderError) as exc:
        build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert "plan_repair_failed" in str(exc.value)


def test_ready_now_candidate_below_entry_zone_is_rejected():
    with pytest.raises(BrokerOrderError) as exc:
        build_sandbox_paper_ticket(
            ready_candidate(current_price=95.0),
            run_id="RUN",
            source_section="S&P 500 Ready Setup",
            quantity=10,
        )
    assert "current_price_below_entry_zone" in str(exc.value)


def test_real_sandbox_pipeline_refreshes_quote_before_ticket(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate(current_price=130.0))
    class BelowZoneQuoteProvider(FakeQuoteProvider):
        def fetch_quotes(self, symbols, **kwargs):
            payload = super().fetch_quotes(symbols, **kwargs)
            for item in payload["snapshots"]:
                item["last_price"] = 95.0
            return payload

    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", BelowZoneQuoteProvider)
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=None,
    )
    assert result["ticket_count"] == 0
    assert "current_price_below_entry_zone" in result["rejected_candidates"][0]["reason"]


def test_earnings_metadata_is_carried_into_sandbox_ticket_and_subject():
    ticket = build_sandbox_paper_ticket(
        ready_candidate(
            report_date="2026-06-04",
            report_time="afterhours",
            earnings_risk_mode="normal",
            hold_through_status="hold_through_override_enabled",
            final_action="sandbox_place_eligible",
            event_risk="High earnings event risk",
        ),
        run_id="RUN",
        source_section="Earnings Calendar Candidate",
        quantity=10,
    )
    assert ticket.report_date == "2026-06-04"
    assert ticket.report_time == "afterhours"
    assert ticket.final_action == "sandbox_place_eligible"
    subject = email_mod.sandbox_order_subject(
        {
            "generated_at": "2026-06-03T12:00:00Z",
            "mode_label": "earnings_calendar",
            "placed_count": 1,
            "preview_only": False,
        }
    )
    assert subject == "Qavorel Sandbox Paper Orders - Earnings Calendar Mode - 1 Placed - 2026-06-03"


@pytest.mark.parametrize(
    "status",
    ["Wait for Pullback", "Breakout Trigger Pending", "Research Plan Pending"],
)
def test_not_ready_statuses_are_rejected(status):
    row = ready_candidate(readiness_badge=status, ready_to_enter=False, plan_status=status)
    with pytest.raises(BrokerOrderError):
        build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)


def test_missing_news_gate_blocks_sandbox_ticket():
    row = ready_candidate()
    for key in ("latest_news_checked", "news_gate_status", "catalyst_action", "catalyst_risk_label"):
        row.pop(key, None)
    with pytest.raises(BrokerOrderError) as exc:
        build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert "latest_news_not_checked" in str(exc.value)


def test_blocked_news_gate_blocks_sandbox_ticket():
    row = ready_candidate(news_gate_status="blocked", catalyst_action="block_sandbox", severe_negative_count=1)
    with pytest.raises(BrokerOrderError) as exc:
        build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert "news_gate_blocked" in str(exc.value)


def test_unavailable_news_override_does_not_bypass_severe_negative():
    row = ready_candidate(
        allow_sandbox_with_news_unavailable=True,
        news_gate_status="blocked",
        catalyst_action="block_sandbox",
        severe_negative_count=1,
    )
    with pytest.raises(BrokerOrderError) as exc:
        build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert "severe_negative_catalyst" in str(exc.value)


def test_severe_negative_requires_explicit_separate_override():
    row = ready_candidate(
        allow_sandbox_with_severe_negative_news=True,
        news_gate_status="blocked",
        catalyst_action="block_sandbox",
        severe_negative_count=1,
    )
    ticket = build_sandbox_paper_ticket(row, run_id="RUN", source_section="S&P 500 Ready Setup", quantity=10)
    assert ticket.news_gate_status == "blocked"


def test_sandbox_unavailable_news_override_logs_audit_event(isolated_ledger, tmp_path):
    path = digest_file(
        tmp_path,
        ready_candidate(
            latest_news_checked=False,
            news_gate_status="unavailable",
            catalyst_action="block_sandbox",
            catalyst_risk_label="News Unavailable",
        ),
    )
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}, "allow_sandbox_with_news_unavailable": True},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=FakeSandboxClient(),
    )
    assert result["ticket_count"] == 1
    audit_text = audit_mod.AUDIT_JSONL.read_text()
    assert "sandbox_news_gate_override_used" in audit_text


def test_pipeline_previews_before_place_and_uses_sandbox_only(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate())
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=client,
    )
    paths = [path for _, path, _ in client.calls]
    assert "/v1/accounts/acct-key/orders/preview.json" in paths
    assert "/v1/accounts/acct-key/orders/place.json" in paths
    assert paths.index("/v1/accounts/acct-key/orders/preview.json") < paths.index("/v1/accounts/acct-key/orders/place.json")
    assert all("api.etrade.com" not in path for path in paths)
    assert result["placed_count"] == 1


def test_pipeline_carries_etrade_quote_validation(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate())
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", FakeQuoteProvider)
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}, "market_data_primary": "etrade", "etrade_market_data": {"enabled": True}, "require_realtime_quotes": True},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=client,
    )
    ticket = result["orders"][0]["ticket"]
    assert ticket["quote_provider"] == "etrade"
    assert ticket["quote_realtime_status"] == "realtime"
    assert ticket["quote_spread_bps"] == 10.0


def test_pipeline_blocks_delayed_quote_when_realtime_required(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate())
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", FakeDelayedQuoteProvider)
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}, "market_data_primary": "etrade", "etrade_market_data": {"enabled": True}, "require_realtime_quotes": True},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=FakeSandboxClient(),
    )
    assert result["ticket_count"] == 0
    assert "quote_not_realtime_delayed" in result["rejected_candidates"][0]["reason"]


def test_pipeline_blocks_place_without_confirmation(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate())
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        confirm_place=False,
        client=client,
    )
    assert result["placed_count"] == 0
    assert not client.calls
    assert "Sandbox place requires --confirm-sandbox-batch-place." in result["preflight_errors"]


def test_failed_preview_does_not_stop_remaining_batch(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate(ticker="AAPL"), ready_candidate(ticker="MSFT"))
    client = FakeSandboxClient(fail_preview_for={"AAPL"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        client=client,
    )
    assert result["preview_succeeded_count"] == 1
    assert result["placed_count"] == 1
    assert result["failed_count"] == 1


def test_sandbox_email_excludes_not_ready_diagnostics(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate(readiness_badge="Wait for Pullback", ready_to_enter=False, plan_status="Wait for Pullback", current_price=130.0, ideal_entry_high=101.0))
    class PullbackQuoteProvider(FakeQuoteProvider):
        def fetch_quotes(self, symbols, **kwargs):
            payload = super().fetch_quotes(symbols, **kwargs)
            for item in payload["snapshots"]:
                item["last_price"] = 130.0
            return payload
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.ETradeMarketDataProvider", PullbackQuoteProvider)
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        send_email=True,
        client=FakeSandboxClient(),
    )
    email_html = Path(result["output_paths"]["email_html"]).read_text()
    assert "No Ready Now sandbox paper orders were placed." in email_html
    assert "Wait for Pullback" not in email_html
    assert result["ticket_count"] == 0


def test_sandbox_email_includes_finnhub_news_gate_status(monkeypatch, tmp_path):
    path = digest_file(tmp_path, ready_candidate())
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        confirm_place=True,
        send_email=True,
        client=client,
    )
    email_html = Path(result["output_paths"]["email_html"]).read_text()
    assert "News Provider" in email_html
    assert "finnhub" in email_html
    assert "News Gate" in email_html


def buy_event(ticker="AAPL", quantity=10, price=100.0, order_id="529"):
    return {
        "qavorel_order_id": f"local-{ticker}",
        "client_order_id": f"CLIENT{ticker}",
        "sandbox_order_id": order_id,
        "broker_order_id": order_id,
        "environment": "sandbox",
        "action": "BUY",
        "ticker": ticker,
        "quantity": quantity,
        "limit_price": price,
        "preview_id": "P1",
        "preview_status": "succeeded",
        "place_status": "succeeded",
        "fill_status": "filled",
        "filled_quantity": quantity,
        "average_fill_price": price,
        "cancel_status": "not_requested",
        "source_section": "S&P 500 Ready Setup",
        "created_at": "2026-06-03T00:00:00Z",
        "placed_at": "2026-06-03T00:00:00Z",
        "production_endpoint_used": False,
        "live_order_placed": False,
    }


def test_list_orders_reads_local_sandbox_ledger(isolated_ledger, monkeypatch):
    append_ledger_event(buy_event("GOOGL", 10, 380.34))
    monkeypatch.setattr(list_mod, "load_token", lambda: None)
    result = list_mod.list_sandbox_orders(include_broker=False)
    assert result["local_order_count"] == 1
    assert result["orders"][0]["ticker"] == "GOOGL"
    assert (isolated_ledger / "latest_sandbox_order_list.html").exists()


def test_pipeline_excludes_existing_sandbox_positions_before_ticket_build(monkeypatch, tmp_path):
    append_ledger_event(buy_event("AAPL", 10, 100.0))
    path = digest_file(tmp_path, ready_candidate(ticker="AAPL"), ready_candidate(ticker="MSFT"))
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}, "_fill_max_total_candidates": 500},
        digest_json_path=path,
        quantity=10,
        max_orders=2,
        confirm_place=True,
        client=client,
        exclude_existing_positions=True,
    )
    assert result["ticket_count"] == 1
    assert result["execution_fill_status"] == "exhausted_all_candidate_producers"
    assert result["search_terminal_status"] == "exhausted_all_candidate_producers"
    assert result["placement_release_status"] == "released_partial_batch_by_explicit_override"
    assert result["execution_built_count"] == 1
    assert result["orders"][0]["ticket"]["ticker"] == "MSFT"
    assert result["execution_fill"]["max_total_candidates"] == 500
    assert result["excluded_existing_positions_count"] == 1
    assert result["excluded_existing_positions"][0]["ticker"] == "AAPL"


def test_pipeline_allows_explicit_partial_execution_batch(monkeypatch, tmp_path):
    append_ledger_event(buy_event("AAPL", 10, 100.0))
    path = digest_file(tmp_path, ready_candidate(ticker="AAPL"), ready_candidate(ticker="MSFT"))
    client = FakeSandboxClient()
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr("projects.alphahunter.trading.sandbox_paper_pipeline.resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=path,
        quantity=10,
        max_orders=2,
        confirm_place=True,
        client=client,
        exclude_existing_positions=True,
        allow_partial_execution_batch=True,
    )
    assert result["ticket_count"] == 1
    assert result["orders"][0]["ticket"]["ticker"] == "MSFT"


def test_list_positions_computes_net_quantities(isolated_ledger):
    append_ledger_event(buy_event("GOOGL", 10, 380.34))
    append_ledger_event(buy_event("V", 10, 326.36))
    result = list_mod.list_sandbox_positions()
    by_ticker = {item["ticker"]: item for item in result["positions"]}
    assert by_ticker["GOOGL"]["net_quantity"] == 10
    assert by_ticker["V"]["net_quantity"] == 10


def test_successful_buy_and_sell_update_net_position(isolated_ledger):
    append_ledger_event(buy_event("AMZN", 10, 270.64))
    append_ledger_event({**buy_event("AMZN", 4, 275.0, order_id="530"), "action": "SELL"})
    pos = {item["ticker"]: item for item in compute_positions()}
    assert pos["AMZN"]["net_quantity"] == 6
    assert pos["AMZN"]["quantity_sold"] == 4


def test_portfolio_attribution_computes_fixed_share_weights(isolated_ledger, monkeypatch):
    append_ledger_event({**buy_event("META", 10, 600.0), "quantity_mode": "fixed_shares"})
    append_ledger_event({**buy_event("OKTA", 10, 100.0, order_id="530"), "quantity_mode": "fixed_shares"})
    monkeypatch.setattr(
        attribution_mod,
        "_fetch_quotes",
        lambda symbols: {
            "META": {"last_price": 630.0, "provider": "test", "quote_freshness_status": "fresh"},
            "OKTA": {"last_price": 90.0, "provider": "test", "quote_freshness_status": "fresh"},
        },
    )
    result = attribution_mod.build_portfolio_attribution()
    by_ticker = {item["ticker"]: item for item in result["positions"]}
    assert by_ticker["META"]["quantity_mode"] == "fixed_shares"
    assert by_ticker["META"]["portfolio_weight"] > by_ticker["OKTA"]["portfolio_weight"]
    assert any("above 25%" in warning for warning in result["warnings"])
    assert (isolated_ledger / "latest_portfolio_attribution.html").exists()


def test_outcome_tracker_initializes_mfe_mae(isolated_ledger, monkeypatch):
    append_ledger_event({**buy_event("META", 10, 600.0), "target_1": 650.0, "invalidation": 570.0})
    monkeypatch.setattr(
        outcome_mod,
        "_fetch_quotes",
        lambda symbols: {"META": {"last_price": 630.0, "provider": "test", "quote_freshness_status": "fresh"}},
    )
    result = outcome_mod.refresh_sandbox_outcomes()
    row = result["outcomes"][0]
    assert row["ticker"] == "META"
    assert row["mfe"] == 30.0
    assert row["mae"] == 0.0
    assert row["forward_returns"]["1D"] == "pending"


def test_learning_report_is_written(isolated_ledger, monkeypatch):
    append_ledger_event(buy_event("META", 10, 600.0))
    monkeypatch.setattr(
        attribution_mod,
        "_fetch_quotes",
        lambda symbols: {"META": {"last_price": 630.0, "provider": "test", "quote_freshness_status": "fresh"}},
    )
    monkeypatch.setattr(
        outcome_mod,
        "_fetch_quotes",
        lambda symbols: {"META": {"last_price": 630.0, "provider": "test", "quote_freshness_status": "fresh"}},
    )
    result = learning_mod.build_portfolio_learning_report()
    assert "Current P/L is too early to judge." in result["lessons_from_this_run"]
    assert (isolated_ledger / "latest_portfolio_learning_report.html").exists()


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"sell_all": True}, 10),
        ({"sell_quantity": 5}, 5),
        ({"sell_percent": 50}, 5),
    ],
)
def test_sandbox_sell_quantity_modes(isolated_ledger, monkeypatch, kwargs, expected):
    append_ledger_event(buy_event("GOOGL", 10, 380.34))
    client = FakeSandboxClient()
    monkeypatch.setattr(sell_mod, "credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr(sell_mod, "load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr(sell_mod, "resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_sell(
        {"email": {"enabled": False}},
        tickers="GOOGL",
        confirm_sell=True,
        client=client,
        **kwargs,
    )
    assert result["placed_count"] == 1
    assert result["orders"][0]["ticket"]["quantity"] == expected


def test_sandbox_sell_limit_uses_fresh_quote_when_available(monkeypatch):
    monkeypatch.setattr(sell_mod, "_fetch_etrade_sell_quote", lambda ticker: {"last_price": 361.25})
    price, source, warnings = sell_mod._sell_limit_price(
        {"ticker": "GOOGL", "last_buy_price": 380.34, "average_buy_price": 380.34},
        limit_source="current-price",
        manual_limit_price=None,
        refresh_quote=True,
    )
    assert price == 361.25
    assert source == "fresh_quote_last_etrade"
    assert warnings == []


def test_sandbox_sell_rejects_no_position(isolated_ledger):
    result = run_sandbox_paper_sell({"email": {"enabled": False}}, tickers="MSFT", confirm_sell=True, client=FakeSandboxClient())
    assert result["placed_count"] == 0
    assert result["rejected"][0]["ticker"] == "MSFT"


def test_sandbox_sell_rejects_quantity_greater_than_position(isolated_ledger):
    append_ledger_event(buy_event("V", 10, 326.36))
    result = run_sandbox_paper_sell({"email": {"enabled": False}}, tickers="V", sell_quantity=11, confirm_sell=True, client=FakeSandboxClient())
    assert result["placed_count"] == 0
    assert "exceeds" in result["rejected"][0]["reason"]


def test_sandbox_sell_preview_before_place_and_requires_confirm(isolated_ledger, monkeypatch):
    append_ledger_event(buy_event("GOOGL", 10, 380.34))
    client = FakeSandboxClient()
    monkeypatch.setattr(sell_mod, "credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr(sell_mod, "load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr(sell_mod, "resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_sell({"email": {"enabled": False}}, tickers="GOOGL", sell_quantity=10, client=client)
    assert result["preview_succeeded_count"] == 1
    assert result["placed_count"] == 0
    preview_paths = [path for _, path, _ in client.calls]
    assert "/v1/accounts/acct-key/orders/preview.json" in preview_paths
    assert "/v1/accounts/acct-key/orders/place.json" not in preview_paths
    client = FakeSandboxClient()
    result = run_sandbox_paper_sell({"email": {"enabled": False}}, tickers="GOOGL", sell_quantity=10, confirm_sell=True, client=client)
    place_paths = [path for _, path, _ in client.calls]
    assert "/v1/accounts/acct-key/orders/preview.json" in place_paths
    assert "/v1/accounts/acct-key/orders/place.json" in place_paths
    assert place_paths.index("/v1/accounts/acct-key/orders/preview.json") < place_paths.index("/v1/accounts/acct-key/orders/place.json")


def test_repeated_sandbox_order_id_does_not_break_positions(isolated_ledger):
    append_ledger_event(buy_event("GOOGL", 10, 380.34, order_id="529"))
    append_ledger_event(buy_event("V", 10, 326.36, order_id="529"))
    positions = compute_positions()
    assert {item["ticker"] for item in positions} == {"GOOGL", "V"}


def test_sell_email_includes_placed_orders_and_excludes_secrets(isolated_ledger, monkeypatch):
    append_ledger_event(buy_event("GOOGL", 10, 380.34))
    client = FakeSandboxClient()
    monkeypatch.setattr(sell_mod, "credentials_from_env", lambda: {"consumer_key": "key", "consumer_secret": "secret"})
    monkeypatch.setattr(sell_mod, "load_token", lambda: OAuthToken(token="tok", token_secret="sec", issued_at="now", environment="sandbox"))
    monkeypatch.setattr(sell_mod, "resolve_account_id_key", lambda **kwargs: "acct-key")
    result = run_sandbox_paper_sell({"email": {"enabled": False}}, tickers="GOOGL", sell_quantity=10, confirm_sell=True, send_email=True, client=client)
    html = Path(result["output_paths"]["email_html"]).read_text()
    assert "GOOGL" in html
    assert "accountIdKey" not in html
    assert "tok" not in html
