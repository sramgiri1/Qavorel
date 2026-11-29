from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.alerts.alert_config import load_alert_config
from projects.alphahunter.nightly.report import DISCLAIMER
from projects.alphahunter.nightly.tests.outcome_test_helpers import sample_candidate


def alert_context(**overrides: Any) -> dict[str, Any]:
    context = {
        "ticker": "TEST",
        "company_name": "TEST Systems",
        "current_rank": 3,
        "previous_rank": 18,
        "brain_v2_score": 86.0,
        "previous_brain_v2_score": 74.0,
        "score_change": 12.0,
        "rank_change": 15.0,
        "confidence": 0.82,
        "confidence_change": 0.0,
        "data_quality": 0.78,
        "data_quality_change": 0.0,
        "risk_flags": [],
        "missing_data": [],
        "provider_conflicts": [],
        "bucket_names": ["new_entrants", "breakout_watch", "volume_surge_watch"],
        "flags": {
            "breakout": {"strong_breakout_candidate": True, "near_52_week_high": True},
            "volume": {"relative_volume_extreme": True},
            "earnings": {"days_until_earnings": 5, "upcoming_earnings_within_14d": True},
        },
        "relative_volume_30d": 2.1,
        "days_until_earnings": 5,
        "outcome_context": {"current_return": 0.02, "max_drawdown_since_selection": -0.03},
        "review_queue_priority": 92,
        "in_review_queue": True,
        "source_paths": {},
    }
    context.update(overrides)
    return context


def scanner_candidate(ticker: str = "TEST", score: float = 80, brain_score: float = 86) -> dict[str, Any]:
    candidate = sample_candidate(ticker, score, brain_score)
    candidate["brain_v2"].update({
        "brain_v2_rank": 3,
        "previous_rank": 18,
        "brain_score_change": 12,
        "rank_change": 15,
        "flags": {
            "breakout": {"strong_breakout_candidate": True, "near_52_week_high": True},
            "volume": {"relative_volume_extreme": True},
            "earnings": {"days_until_earnings": 5, "upcoming_earnings_within_14d": True},
        },
    })
    candidate["signals"]["relative_volume_30d"] = 2.1
    return candidate


def write_alert_fixture(temp: Path, candidates: list[dict[str, Any]] | None = None) -> Path:
    candidates = candidates or [scanner_candidate()]
    latest = temp / "latest_report.json"
    top = temp / "top_25.json"
    brain = temp / "brain_v2_top_25.json"
    diagnostics = temp / "candidate_diagnostics.json"
    triage_summary = temp / "latest_triage_summary.json"
    triage_report = temp / "latest_triage_report.json"
    review_queue = temp / "review_queue.json"
    outcomes = temp / "candidate_outcomes.json"
    watchlist = temp / "watchlist_memory.json"
    dropped = temp / "dropped_candidates.json"
    provider = temp / "provider_summary.json"
    run_log = temp / "run_log.json"
    latest.write_text(json.dumps({"top_25": candidates}), encoding="utf-8")
    latest.with_suffix(".md").write_text("# Report\n\n## Disclaimer\n\n" + DISCLAIMER, encoding="utf-8")
    top.write_text(json.dumps(candidates), encoding="utf-8")
    brain.write_text(json.dumps(candidates), encoding="utf-8")
    diagnostics.write_text(json.dumps([{"ticker": item["ticker"], "quality_status": "needs_review", "data_quality": 0.78} for item in candidates]), encoding="utf-8")
    buckets = {
        "new_entrants": [{"ticker": candidates[0]["ticker"]}],
        "breakout_watch": [{"ticker": candidates[0]["ticker"]}],
        "volume_surge_watch": [{"ticker": candidates[0]["ticker"]}],
        "confirmed_watchlist": [],
        "upcoming_earnings_watch": [{"ticker": candidates[0]["ticker"]}],
        "high_risk": [],
        "data_issue_candidates": [],
        "weak_outcome_candidates": [],
        "dropped_from_top_25": [],
    }
    review_items = [{"ticker": candidates[0]["ticker"], "company_name": candidates[0]["company_name"], "priority_score": 92, "bucket_names": ["new_entrants"]}]
    triage_summary.write_text(json.dumps({"review_queue_count": 1}), encoding="utf-8")
    triage_report.write_text(json.dumps({"buckets": buckets, "review_queue": review_items}), encoding="utf-8")
    review_queue.write_text(json.dumps(review_items), encoding="utf-8")
    outcomes.write_text(json.dumps([{"selection": {"ticker": candidates[0]["ticker"]}, "outcome": {"ticker": candidates[0]["ticker"], "current_return": -0.06, "max_drawdown_since_selection": -0.12}}]), encoding="utf-8")
    watchlist.write_text(json.dumps([]), encoding="utf-8")
    dropped.write_text(json.dumps([{"ticker": "OLD", "company_name": "Old Systems", "last_rank": 5, "last_brain_v2_score": 88, "score_change": -12, "reason_inferred": "score_declined"}]), encoding="utf-8")
    provider.write_text(json.dumps({}), encoding="utf-8")
    run_log.write_text(json.dumps({}), encoding="utf-8")
    config = load_alert_config()
    config["input_files"].update({
        "latest_report_json": str(latest),
        "top_25_json": str(top),
        "brain_v2_top_25_json": str(brain),
        "candidate_diagnostics_json": str(diagnostics),
        "triage_summary_json": str(triage_summary),
        "triage_report_json": str(triage_report),
        "review_queue_json": str(review_queue),
        "candidate_outcomes_json": str(outcomes),
        "watchlist_memory_json": str(watchlist),
        "dropped_candidates_json": str(dropped),
        "provider_summary_json": str(provider),
        "run_log_json": str(run_log),
    })
    out = temp / "alerts"
    config["output"] = {
        "alert_dir": str(out),
        "latest_alerts_json": str(out / "latest_alerts.json"),
        "latest_alerts_md": str(out / "latest_alerts.md"),
        "latest_alert_summary_json": str(out / "latest_alert_summary.json"),
        "alert_history_json": str(out / "alert_history.json"),
    }
    path = temp / "alert_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path
