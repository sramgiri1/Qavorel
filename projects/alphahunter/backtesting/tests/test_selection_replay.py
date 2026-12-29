import json
from datetime import date, timedelta

from projects.alphahunter.backtesting.selection_replay.constituents import constituents_as_of
from projects.alphahunter.backtesting.selection_replay.metrics import sleeve_metrics, turnover_rate
from projects.alphahunter.backtesting.selection_replay.prices import pit_history
from projects.alphahunter.backtesting.selection_replay.replay import sample_session_dates
from projects.alphahunter.backtesting.selection_replay.simulate import plan_entry_fill, simulate_trade
from projects.alphahunter.nightly.ranking import apply_top_n_retention
from projects.alphahunter.trading.sandbox_batch_risk import remaining_batch_slots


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


def test_pit_history_is_continuous_and_latest_price_is_traded():
    # Yahoo Close is split-adjusted to the latest date.
    history = [
        {"date": "2020-01-02", "open": 6.0, "high": 6.0, "low": 6.0, "close": 6.0, "adjusted_close": 5.9, "volume": 4000},
        {"date": "2021-07-19", "open": 6.0, "high": 6.0, "low": 6.0, "close": 6.0, "adjusted_close": 5.9, "volume": 4000},
        {"date": "2024-06-10", "open": 120.0, "high": 120.0, "low": 120.0, "close": 120.0, "adjusted_close": 120.0, "volume": 100},
    ]
    splits = [{"date": "2021-07-20", "ratio": 4.0}, {"date": "2024-06-10", "ratio": 10.0}]
    series = pit_history(history, as_of="2021-07-19", splits=splits, already_unadjusted=False)
    assert series[-1]["close"] == 240.0
    assert series[0]["close"] == 240.0
    later = pit_history(history, as_of="2024-06-10", splits=splits, already_unadjusted=False)
    assert later[-1]["close"] == 120.0
    assert later[0]["close"] == 6.0


def test_sample_dates_respect_warmup_and_leave_forward_bars():
    history = _history(days=800)
    dates = sample_session_dates(history, warmup_days=756, step=5)
    assert dates
    assert dates[0] == history[756]["date"]
    assert dates[-1] < history[-1]["date"]


def test_entry_bar_stop_and_gap_through_fill():
    history = _history(days=8, start=100)
    history[1]["open"] = 100.0
    history[1]["low"] = 90.0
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
    assert trade["exit_date"] == history[1]["date"]

    gapped = [dict(row) for row in history]
    gapped[1]["open"] = 100.0
    gapped[1]["low"] = 99.0
    gapped[2]["open"] = 90.0
    gapped[2]["low"] = 89.0
    gap_trade = simulate_trade(plan, gapped, as_of=gapped[0]["date"], horizon_days=8)
    assert gap_trade["exit_reason"] == "gap_stop"
    assert gap_trade["exit_price"] < 90.0


def test_invalid_plan_geometry_is_rejected():
    history = _history(days=6, start=100)
    plan = {
        "ticker": "AAA",
        "plan_status": "Entry Zone Active",
        "target_2": 90,
        "invalidation": 95,
    }
    rejected = simulate_trade(plan, history, as_of=history[0]["date"])
    assert rejected and rejected.get("reject_reason") == "fill_outside_plan"


def test_historical_constituents_and_rank_band_and_slots():
    members_2020 = set(constituents_as_of("2020-01-02"))
    members_now = set(constituents_as_of("2026-12-28"))
    assert "AAPL" in members_now
    assert members_2020 != members_now or "AAPL" in members_2020
    ranked = [
        {"ticker": "NEW", "top5_score": 80.2},
        {"ticker": "OLD", "top5_score": 80.0},
    ]
    selected = apply_top_n_retention(ranked, ["OLD"], score_key="top5_score", top_n=1, selected=[ranked[0]])
    assert selected[0]["ticker"] == "OLD"
    again = apply_top_n_retention(ranked, ["OLD"], score_key="top5_score", top_n=1, selected=selected)
    assert [row["ticker"] for row in again] == [row["ticker"] for row in selected]
    slots = remaining_batch_slots(
        new_positions_today=2,
        remaining_candidates=8,
        config={"limits": {"sandbox_max_new_positions_per_day": 5}},
        max_orders=3,
        orders_placed_this_run=1,
    )
    assert slots == 2


def test_flat_price_with_dividends_is_not_a_fake_loss():
    history = []
    for idx in range(6):
        history.append({"date": f"2024-01-0{idx+2}", "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "adjusted_close": 90.0, "volume": 1000})
    plan = {"ticker": "AAA", "plan_status": "Entry Zone Active", "target_2": 130, "invalidation": 90}
    trade = simulate_trade(plan, history, as_of=history[0]["date"], horizon_days=3)
    assert trade is not None
    assert trade["exit_reason"] == "horizon"
    assert -0.01 < trade["return_pct"] < 0


def test_plan_after_split_is_rescaled_onto_trade_series():
    from projects.alphahunter.backtesting.selection_replay.prices import rescale_plan_to_trade_series

    # As-of traded prices are 4x the later split-adjusted series.
    history = [
        {"date": "2021-07-19", "open": 700.0, "high": 700.0, "low": 700.0, "close": 700.0, "volume": 1000},
        {"date": "2021-07-20", "open": 180.0, "high": 190.0, "low": 175.0, "close": 185.0, "volume": 4000},
        {"date": "2021-07-21", "open": 186.0, "high": 200.0, "low": 180.0, "close": 198.0, "volume": 4000},
    ]
    plan = {
        "ticker": "NVDA",
        "plan_status": "Entry Zone Active",
        "invalidation": 680.0,
        "target_2": 900.0,
    }
    scaled = rescale_plan_to_trade_series(plan, split_factor=4.0)
    assert scaled["invalidation"] == 170.0
    assert scaled["target_2"] == 225.0
    trade = simulate_trade(scaled, history, as_of="2021-07-19", horizon_days=2)
    assert trade is not None
    assert trade.get("rejected") is not True
    assert 170.0 < trade["entry_price"] < 200.0
    assert trade["exit_price"] < 250.0


def test_retention_respects_sector_cap_and_non_sp500_rule():
    candidates = [
        {"ticker": "NEW", "top5_score": 80.2, "sector": "Tech", "sp500_member": False},
        {"ticker": "B", "top5_score": 80.1, "sector": "Tech", "sp500_member": False},
        {"ticker": "C", "top5_score": 80.0, "sector": "Health", "sp500_member": False},
        {"ticker": "OLD", "top5_score": 79.9, "sector": "Tech", "sp500_member": True},
    ]
    selected = apply_top_n_retention(candidates, ["OLD"], score_key="top5_score", top_n=3, selected=candidates[:3])
    assert "OLD" not in {row["ticker"] for row in selected}
    assert {row["ticker"] for row in selected} == {"NEW", "B", "C"}


def test_top5_rerun_same_session_keeps_prior_session_picks(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from projects.alphahunter.nightly.core_watchlist.top5_selector import _previous_top5_tickers
    from projects.alphahunter.nightly.replay_clock import pin_clock

    out = tmp_path / "out"
    out.mkdir()
    pin_clock(datetime(2026, 12, 28, 18, 0, tzinfo=ZoneInfo("America/New_York")))
    try:
        (out / "prior_session_sp500_top5.json").write_text(
            json.dumps({"generated_at": "2026-12-24T23:00:00Z", "top5": [{"ticker": "OLD"}]}),
            encoding="utf-8",
        )
        (out / "latest_sp500_top5.json").write_text(
            json.dumps({"generated_at": "2026-12-28T23:00:00Z", "top5": [{"ticker": "NEW"}]}),
            encoding="utf-8",
        )
        assert _previous_top5_tickers(out) == ["OLD"]
        assert _previous_top5_tickers(out) == ["OLD"]
    finally:
        pin_clock(None)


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
    assert metrics["exposure"] == 0.75
