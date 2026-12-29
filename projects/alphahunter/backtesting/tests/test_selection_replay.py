from datetime import date, timedelta

from projects.alphahunter.backtesting.selection_replay.constituents import constituents_as_of
from projects.alphahunter.backtesting.selection_replay.metrics import sleeve_metrics, turnover_rate
from projects.alphahunter.backtesting.selection_replay.prices import pit_history
from projects.alphahunter.backtesting.selection_replay.replay import sample_session_dates
from projects.alphahunter.backtesting.selection_replay.simulate import plan_entry_fill, simulate_trade
from projects.alphahunter.nightly.ranking import retain_within_band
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
    assert simulate_trade(plan, history, as_of=history[0]["date"]) is None


def test_historical_constituents_and_rank_band_and_slots():
    members_2020 = set(constituents_as_of("2020-01-02"))
    members_now = set(constituents_as_of("2026-12-28"))
    assert "AAPL" in members_now
    assert members_2020 != members_now or "AAPL" in members_2020
    ranked = [
        {"ticker": "NEW", "top5_score": 80.2},
        {"ticker": "OLD", "top5_score": 80.0},
    ]
    kept = retain_within_band(ranked, ["OLD"], score_key="top5_score", top_n=1)
    assert kept[0]["ticker"] == "OLD"
    slots = remaining_batch_slots(
        new_positions_today=2,
        remaining_candidates=8,
        config={"limits": {"sandbox_max_new_positions_per_day": 5}},
        max_orders=3,
        orders_placed_this_run=1,
    )
    assert slots == 2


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
