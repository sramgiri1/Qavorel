from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.report import DISCLAIMER


def candidate(ticker: str, rank: int, score: float, *, confidence: float = 0.8, data_quality: float = 0.8, high_risk: bool = False, breakout: bool = False, new: bool = False, above_200: bool = True, return_5d: float | None = 0.05) -> dict[str, Any]:
    selection_price = 10.0
    outcome_windows = {
        "one_week": {
            "window_name": "one_week",
            "trading_days": 5,
            "target_price": selection_price * (1 + return_5d) if return_5d is not None else None,
            "target_price_date": "2026-06-05" if return_5d is not None else None,
            "return_value": return_5d,
            "status": "complete" if return_5d is not None else "pending",
        },
        "one_month": {"window_name": "one_month", "trading_days": 21, "return_value": None, "status": "pending"},
        "three_months": {"window_name": "three_months", "trading_days": 63, "return_value": None, "status": "pending"},
    }
    selection = {
        "selection_id": f"{ticker}_2026-05-30_{rank}",
        "ticker": ticker,
        "company_name": f"{ticker} Corp",
        "selection_date": "2026-05-30",
        "selection_timestamp": "2026-05-30T12:00:00Z",
        "selection_rank": rank,
        "brain_v2_score": score,
        "base_score": score - 5,
        "confidence": confidence,
        "quality_status": "high_risk" if high_risk else "reasonable_candidate",
        "sector": "Technology",
        "industry": "Software",
        "tailwind_category": "datacenter",
        "risk_flags": ["high_debt"] if high_risk else [],
        "missing_data": [],
        "provider_quality_band": "high" if data_quality >= 0.85 else "medium" if data_quality >= 0.65 else "low",
        "selection_price": selection_price,
        "selection_price_date": "2026-05-30",
        "price_above_200dma": above_200,
        "breakout": breakout,
        "new_entrant": new,
        "source_report_path": "mock",
    }
    outcome = {
        "ticker": ticker,
        "selection_date": "2026-05-30",
        "current_return": return_5d,
        "outcome_windows": outcome_windows,
        "max_drawdown_since_selection": -0.03,
        "status": "partially_matured",
        "original_quality_status": selection["quality_status"],
    }
    return {"selection": selection, "outcome": outcome}


def write_backtest_fixture(temp: Path, records: list[dict[str, Any]] | None = None) -> Path:
    records = records or [candidate("AAA", 1, 90, return_5d=0.1), candidate("BBB", 2, 80, high_risk=True, return_5d=-0.05)]
    outcome_dir = temp / "outcomes"
    triage_dir = temp / "triage"
    output_dir = temp / "backtests"
    history_dir = temp / "history"
    outcome_dir.mkdir()
    triage_dir.mkdir()
    history_dir.mkdir()
    candidate_outcomes = outcome_dir / "candidate_outcomes.json"
    selection_history = outcome_dir / "selection_history.json"
    review_queue = triage_dir / "review_queue.json"
    latest_report = temp / "latest_report.json"
    candidate_outcomes.write_text(json.dumps(records), encoding="utf-8")
    selection_history.write_text(json.dumps([{"date": "2026-05-30", "tickers": [record["selection"]["ticker"] for record in records]}]), encoding="utf-8")
    review_queue.write_text(json.dumps([{"ticker": "AAA", "priority_score": 95}]), encoding="utf-8")
    latest_report.write_text(json.dumps({"top_25": []}), encoding="utf-8")
    latest_report.with_suffix(".md").write_text("# Report\n\n## Disclaimer\n\n" + DISCLAIMER, encoding="utf-8")
    (temp / "run_log.json").write_text(json.dumps({}), encoding="utf-8")
    config = load_backtest_config()
    config["input_files"].update({
        "scanner_history_dir": str(history_dir),
        "candidate_outcomes_json": str(candidate_outcomes),
        "selection_history_json": str(selection_history),
        "triage_review_queue_json": str(review_queue),
        "latest_report_json": str(latest_report),
        "run_log_json": str(temp / "run_log.json"),
    })
    config["output"] = {
        "backtest_dir": str(output_dir),
        "latest_backtest_json": str(output_dir / "latest_lightweight_backtest.json"),
        "latest_backtest_md": str(output_dir / "latest_lightweight_backtest.md"),
        "latest_backtest_summary_json": str(output_dir / "latest_lightweight_backtest_summary.json"),
        "strategy_results_json": str(output_dir / "strategy_results.json"),
        "filter_comparison_json": str(output_dir / "filter_comparison.json"),
    }
    config_path = temp / "backtest_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path
