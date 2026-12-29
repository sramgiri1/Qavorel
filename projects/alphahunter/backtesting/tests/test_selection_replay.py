import json
from datetime import date, timedelta
from pathlib import Path

from projects.alphahunter.backtesting.selection_replay.metrics import sleeve_metrics, turnover_rate
from projects.alphahunter.backtesting.selection_replay.replay import sample_session_dates, slice_history
from projects.alphahunter.backtesting.selection_replay.simulate import plan_entry_fill, simulate_trade


def _history(days: int = 30, start: float = 100.0) -> list[dict]:
    first = date(2024, 1, 2)
    rows = []
    for idx in range(days):
        close = start + idx
        rows.append(
            {
                "date": (first + timedelta(days=idx)).isoformat(),
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000,
            }
        )
    return rows


def test_replay_uses_unadjusted_close_for_point_in_time_price():
    from projects.alphahunter.backtesting.selection_replay.replay import _write_pit_caches

    history = _history(days=5, start=100)
    history[-1]["close"] = 80.0
    history[-1]["adjusted_close"] = 20.0
    work = Path("/tmp/qavorel-pit-price-test")
    if work.exists():
        import shutil
        shutil.rmtree(work)
    _write_pit_caches(
        work,
        {"AAA": {"company_name": "AAA", "sector": "Tech", "price_history": history}},
        history[-1]["date"],
        {"sp500": ["AAA"], "emerging_seeds": [], "all": ["AAA"]},
    )
    payload = json.loads((work / "provider_cache" / "canonical_AAA_all.json").read_text(encoding="utf-8"))
    assert payload["data"]["latest_price"] == 80.0
    assert payload["data"]["price_history"][-1]["adjusted_close"] == 80.0


def test_split_unadjust_restores_pre_split_traded_price(monkeypatch):
    from projects.alphahunter.backtesting.selection_replay import cache as cache_mod

    monkeypatch.setattr(cache_mod, "_split_events", lambda ticker: [("2021-07-20", 4.0), ("2024-06-10", 10.0)])
    history = [{"date": "2020-01-02", "open": 6.0, "high": 6.0, "low": 6.0, "close": 6.0, "adjusted_close": 5.9, "volume": 4000}]
    restored = cache_mod.unadjust_history_for_splits("NVDA", history)[0]
    assert restored["close"] == 240.0
    assert restored["volume"] == 100.0


def test_slice_history_has_no_lookahead():
    history = _history()
    sliced = slice_history(history, "2024-01-10")
    assert sliced[-1]["date"] == "2024-01-10"
    assert all(row["date"] <= "2024-01-10" for row in sliced)


def test_sample_dates_respect_warmup_and_leave_forward_bars():
    history = _history(days=800)
    dates = sample_session_dates(history, warmup_days=756, step=5)
    assert dates
    assert dates[0] == history[756]["date"]
    assert dates[-1] < history[-1]["date"]


def test_next_open_entry_and_stop_exit_include_costs():
    history = _history(days=12, start=100)
    history[3]["low"] = 90
    plan = {
        "ticker": "AAA",
        "plan_status": "Entry Zone Active",
        "ideal_entry_low": 99,
        "ideal_entry_high": 102,
        "target_2": 130,
        "invalidation": 95,
    }
    fill = plan_entry_fill(plan, history[1:])
    assert fill["rule"] == "next_session_open"
    trade = simulate_trade(plan, history, as_of=history[0]["date"], horizon_days=8)
    assert trade is not None
    assert trade["exit_reason"] == "stop"
    assert trade["entry_price"] > history[1]["open"]
    assert trade["return_pct"] < 0
    held = simulate_trade(
        {**plan, "invalidation": 1, "target_2": 1000, "plan_status": "Entry Zone Active"},
        history,
        as_of=history[0]["date"],
        horizon_days=21,
        until_date=history[5]["date"],
    )
    assert held["exit_reason"] == "rebalance"
    assert held["exit_date"] == history[5]["date"]


def test_turnover_and_metrics_are_computed():
    assert abs(turnover_rate(["AAA", "BBB"], ["BBB", "CCC"]) - (1 - 1 / 3)) < 1e-9
    metrics = sleeve_metrics(
        equity_curve=[{"date": "2024-01-02", "value": 100.0}, {"date": "2024-12-31", "value": 110.0}],
        trades=[{"return_pct": 0.1}, {"return_pct": -0.05}],
        exposures=[1.0, 0.5],
        turnovers=[0.2],
    )
    assert metrics["trade_count"] == 2
    assert metrics["win_rate"] == 0.5
    assert metrics["total_return"] == 0.1
