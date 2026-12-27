from __future__ import annotations

import json
import multiprocessing
from pathlib import Path

import pytest

from projects.alphahunter.broker.etrade.etrade_config import (
    EXAMPLE_CONFIG_PATH,
    LOCAL_CONFIG_PATH,
    MissingBrokerConfigError,
    load_etrade_config,
)
from projects.alphahunter.trading import sandbox_paper_ledger as ledger
from projects.alphahunter.trading.execution_fill.execution_fill_config import request_for_sandbox
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.live_readiness import live_lock_status
from projects.alphahunter.trading.runtime_config import resolve_trading_automation_config_path
from projects.alphahunter.trading.tests.test_execution_fill_engine import FakeTicket, _candidate


def _bind_ledger(out: Path) -> None:
    ledger.OUT = out
    ledger.LEDGER_JSON = out / "sandbox_paper_ledger.json"
    ledger.LEDGER_JSONL = out / "sandbox_paper_ledger.jsonl"
    ledger.POSITIONS_JSON = out / "sandbox_paper_positions.json"
    ledger.POSITIONS_HTML = out / "sandbox_paper_positions.html"
    ledger.LATEST_ORDERS_JSON = out / "latest_sandbox_paper_orders.json"
    ledger.LEDGER_LOCK = out / "sandbox_paper_ledger.lock"


@pytest.fixture(autouse=True)
def isolated_ledger(monkeypatch, tmp_path):
    out = tmp_path / "sandbox_paper"
    monkeypatch.setattr(ledger, "OUT", out)
    monkeypatch.setattr(ledger, "LEDGER_JSON", out / "sandbox_paper_ledger.json")
    monkeypatch.setattr(ledger, "LEDGER_JSONL", out / "sandbox_paper_ledger.jsonl")
    monkeypatch.setattr(ledger, "POSITIONS_JSON", out / "sandbox_paper_positions.json")
    monkeypatch.setattr(ledger, "POSITIONS_HTML", out / "sandbox_paper_positions.html")
    monkeypatch.setattr(ledger, "LATEST_ORDERS_JSON", out / "latest_sandbox_paper_orders.json")
    monkeypatch.setattr(ledger, "LEDGER_LOCK", out / "sandbox_paper_ledger.lock")
    return out


def _append_worker(out: str, ticker: str) -> None:
    from projects.alphahunter.trading import sandbox_paper_ledger as child_ledger

    _bind_ledger(Path(out))
    child_ledger.append_ledger_event({"ticker": ticker, "action": "BUY", "quantity": 1, "limit_price": 10, "place_status": "succeeded"})


def test_parallel_ledger_appends_do_not_drop_events(isolated_ledger):
    workers = []
    tickers = [f"T{i:02d}" for i in range(8)]
    for ticker in tickers:
        proc = multiprocessing.Process(target=_append_worker, args=(str(isolated_ledger), ticker))
        workers.append(proc)
        proc.start()
    for proc in workers:
        proc.join(timeout=20)
        assert proc.exitcode == 0
    events = ledger.read_ledger_events()
    assert sorted(item["ticker"] for item in events) == tickers
    payload = json.loads((isolated_ledger / "sandbox_paper_ledger.json").read_text(encoding="utf-8"))
    assert len(payload["events"]) == 8


def test_exclude_open_orders_skips_symbols_before_ticket_release():
    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=False,
        confirm_place=True,
        exclude_existing_holdings=False,
    )
    req.exclude_open_orders = True
    req.open_order_tickers = ["AAPL"]
    req.open_orders_loaded = True
    result = run_execution_fill(
        req,
        [_candidate("AAPL"), _candidate("MSFT")],
        ticket_builder=lambda row, run_id, source_section, quantity, account_id_key_source: FakeTicket(ticker=row["ticker"], quantity=quantity),
        write_outputs=False,
    )
    assert result.tickets_for_broker[0].ticker == "MSFT"
    assert any(item.get("reason") == "open_order_excluded" or item.get("ticker") == "AAPL" for item in result.rejections)


def test_exclude_open_orders_reads_injected_broker_client():
    class Client:
        def open_orders(self, account_id_key):
            return {"Orders": [{"orderId": "1", "symbol": "AAPL", "status": "OPEN"}]}

        def positions(self, account_id_key):
            return {"positions": []}

        def balance(self, account_id_key):
            return {"cashBuyingPower": 1000}

    req = request_for_sandbox(
        run_id="RUN",
        profile_name="sandbox-5",
        target_ticket_count=1,
        quantity=10,
        preview_only=True,
        confirm_place=False,
        exclude_existing_holdings=False,
    )
    result = run_execution_fill(
        req,
        [_candidate("AAPL"), _candidate("MSFT")],
        ticket_builder=lambda row, run_id, source_section, quantity, account_id_key_source: FakeTicket(ticker=row["ticker"], quantity=quantity),
        write_outputs=False,
        broker_client=Client(),
        account_id_key="acct",
    )
    assert [ticket.ticker for ticket in result.built_tickets] == ["MSFT"]


def test_missing_local_broker_config_raises_actionable_error(monkeypatch, tmp_path):
    monkeypatch.delenv("QAVOREL_ETRADE_CONFIG", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_CONFIG", raising=False)
    monkeypatch.setattr("projects.alphahunter.broker.etrade.etrade_config.LOCAL_CONFIG_PATH", tmp_path / "missing.json")
    with pytest.raises(MissingBrokerConfigError, match="explicit local config"):
        load_etrade_config()


def test_explicit_example_config_path_is_allowed():
    cfg = load_etrade_config(EXAMPLE_CONFIG_PATH)
    assert cfg["allow_live_place"] is False
    assert LOCAL_CONFIG_PATH.name == "etrade_config.json"


def test_trading_automation_config_requires_explicit_local_copy(monkeypatch, tmp_path):
    monkeypatch.delenv("QAVOREL_AUTOMATION_CONFIG", raising=False)
    monkeypatch.delenv("ALPHAHUNTER_AUTOMATION_CONFIG", raising=False)
    monkeypatch.setattr("projects.alphahunter.trading.runtime_config.AUTOMATION_LOCAL_CONFIG_PATH", tmp_path / "missing.json")
    with pytest.raises(MissingBrokerConfigError, match="explicit local automation config"):
        resolve_trading_automation_config_path()


def test_live_lock_and_safety_gate_invariants():
    cfg = load_etrade_config()
    status = live_lock_status(cfg)
    assert cfg["enabled"] is False
    assert cfg["allow_live_place"] is False
    assert cfg["kill_switch_enabled"] is True
    assert status["live_trading_locked"] is True
    assert status["production_place_disabled"] is True
