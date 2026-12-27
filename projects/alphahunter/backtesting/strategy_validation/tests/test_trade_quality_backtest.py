from projects.alphahunter.backtesting.strategy_validation.entry_fill_simulator import simulate_entry_fill
from projects.alphahunter.backtesting.strategy_validation.exit_rule_simulator import simulate_exit
from projects.alphahunter.backtesting.strategy_validation.same_day_exit_validator import same_day_exit_violations
from projects.alphahunter.backtesting.strategy_validation.trade_quality_backtest import run_trade_quality_backtest


def test_entry_and_exit_simulators_use_local_bars_only():
    plan = {"ideal_entry_low": 99, "ideal_entry_high": 101, "ideal_entry_mid": 100, "target_1": 105, "target_2": 110, "invalidation_level": 95, "plan_timestamp": "2026-01-01"}
    bars = [
        {"date": "2026-01-01", "low": 100, "high": 102},
        {"date": "2026-01-02", "low": 100, "high": 102},
        {"date": "2026-01-03", "low": 101, "high": 106},
    ]
    entry = simulate_entry_fill(plan, bars)
    assert entry["filled"]
    assert entry["fill_index"] != 0
    exit_result = simulate_exit(plan, bars, start_index=entry["fill_index"])
    assert exit_result["completed"]
    assert exit_result["outcome"] == "target_1"


def test_same_day_exit_validator_flags_violations():
    violations = same_day_exit_violations([{"entry_date": "2026-01-01", "exit_date": "2026-01-01"}])
    assert len(violations) == 1


def test_backtest_report_blocks_live_when_no_validated_history():
    payload = run_trade_quality_backtest(latest_top_picks=False)
    assert payload["live_trading_ready"] is False
    assert "insufficient_validated_history_or_expectancy" in payload["live_trading_blockers"]

