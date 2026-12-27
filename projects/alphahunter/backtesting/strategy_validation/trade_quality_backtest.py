"""Backtest Top Pick trade rules before any broker workflow."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any

from projects.alphahunter.branding.brand import EVIDENCE_LAB_NAME

from .entry_fill_simulator import simulate_entry_fill
from .exit_rule_simulator import simulate_exit
from .same_day_exit_validator import same_day_exit_violations
from .strategy_validation_report import write_strategy_validation_report
from .trade_strategy_config import DEFAULT_STRATEGY_VALIDATION_CONFIG

TOP_PICKS_PATH = Path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Backtest {EVIDENCE_LAB_NAME} setup trade rules")
    parser.add_argument("--latest-top-picks", action="store_true")
    args = parser.parse_args(argv)
    payload = run_trade_quality_backtest(latest_top_picks=args.latest_top_picks)
    paths = write_strategy_validation_report(payload)
    print(f"Strategy validation: {payload.get('live_trading_ready')} ({paths['strategy_validation_html']})")
    return 0


def run_trade_quality_backtest(*, latest_top_picks: bool = False, config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_STRATEGY_VALIDATION_CONFIG, **(config or {})}
    picks = _load_picks() if latest_top_picks else []
    trades: list[dict[str, Any]] = []
    no_fill_count = 0
    for pick in picks:
        bars = pick.get("price_history") if isinstance(pick.get("price_history"), list) else []
        pick = {**pick, "slippage_bps": cfg.get("slippage_bps"), "transaction_cost": cfg.get("transaction_cost")}
        entry = simulate_entry_fill(pick, bars, slippage_bps=float(cfg.get("slippage_bps") or 0), commission_per_trade=float(cfg.get("transaction_cost") or 0))
        if not entry.get("filled"):
            no_fill_count += 1
            continue
        exit_result = simulate_exit(
            pick,
            bars,
            start_index=int(entry.get("fill_index", 0)),
            slippage_bps=float(cfg.get("slippage_bps") or 0),
            commission_per_trade=float(cfg.get("transaction_cost") or 0),
            entry_price=float(entry.get("fill_price") or 0) or None,
        )
        trade = {
            "ticker": pick.get("ticker"),
            "entry_date": entry.get("fill_date"),
            "entry_price": entry.get("fill_price"),
            "completed": bool(exit_result.get("completed")),
            "exit_date": exit_result.get("exit_date"),
            "outcome": exit_result.get("outcome"),
            "r_multiple": exit_result.get("r_multiple"),
        }
        trades.append(trade)
    completed = [trade for trade in trades if trade.get("completed")]
    r_values = [float(trade["r_multiple"]) for trade in completed if trade.get("r_multiple") is not None]
    violations = same_day_exit_violations(completed)
    expectancy = mean(r_values) if r_values else 0.0
    live_ready = (
        len(completed) >= int(cfg["minimum_completed_trades"])
        and expectancy > 0
        and not violations
        and not any(trade.get("outcome") == "invalid_geometry" for trade in completed)
    )
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "mode": "latest_top_picks" if latest_top_picks else "none",
        "total_simulated_trades": len(trades),
        "completed_trades": len(completed),
        "no_fill_count": no_fill_count,
        "win_rate": round(sum(1 for trade in completed if (trade.get("r_multiple") or 0) > 0) / len(completed), 4) if completed else 0,
        "average_r": round(expectancy, 4),
        "median_r": round(median(r_values), 4) if r_values else 0,
        "max_drawdown": 0,
        "target_1_hit_rate": _rate(completed, "target_1"),
        "target_2_hit_rate": _rate(completed, "target_2"),
        "invalidation_hit_rate": _rate(completed, "invalidation"),
        "same_day_exit_count": len(violations),
        "emergency_exit_count": sum(1 for trade in completed if trade.get("emergency_exit")),
        "rule_violations": ["same_day_exit"] if violations else [],
        "live_trading_ready": live_ready,
        "live_trading_blockers": [] if live_ready else ["insufficient_validated_history_or_expectancy"],
        "trades": trades,
    }


def _load_picks(path: Path = TOP_PICKS_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        rows = payload.get("top5") or payload.get("top_picks") or payload.get("picks") or []
        return [row for row in rows if isinstance(row, dict)]
    return [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []


def _rate(trades: list[dict[str, Any]], outcome: str) -> float:
    if not trades:
        return 0.0
    return round(sum(1 for trade in trades if trade.get("outcome") == outcome) / len(trades), 4)


if __name__ == "__main__":
    raise SystemExit(main())
