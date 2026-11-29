from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.report import DISCLAIMER
from projects.alphahunter.nightly.tests.outcome_test_helpers import sample_candidate
from projects.alphahunter.nightly.triage.triage_config import load_triage_config


def triage_candidate(**overrides: Any) -> dict[str, Any]:
    candidate = {
        "ticker": "TEST",
        "company_name": "Test Systems",
        "current_rank": 1,
        "previous_rank": None,
        "brain_v2_score": 82.0,
        "previous_brain_v2_score": 75.0,
        "brain_score_change": 7.0,
        "rank_change": 6,
        "confidence_change": 0.06,
        "base_score": 80.0,
        "confidence": 0.8,
        "data_quality": 0.85,
        "quality_status": "reasonable_candidate",
        "sector": "Technology",
        "industry": "Software",
        "tailwind_category": "datacenter",
        "flags": {
            "breakout": {"fresh_breakout_candidate": True, "strong_breakout_candidate": False, "near_52_week_high": True},
            "volume": {"relative_volume_high": True, "relative_volume_extreme": False},
            "earnings": {"upcoming_earnings_within_14d": True, "days_until_earnings": 7},
        },
        "relative_volume_30d": 1.6,
        "risk_flags": [],
        "missing_data": [],
        "positive_drivers": [],
        "negative_drivers": [],
        "outcome_context": {"current_return": 0.02, "max_drawdown_since_selection": -0.03},
        "days_in_watchlist": 3,
        "times_in_top_25": 4,
        "first_seen_date": "2026-05-28",
        "last_seen_date": "2026-05-30",
        "upcoming_earnings_date": "2026-06-06",
        "days_until_earnings": 7,
        "provider_quality_band": "high",
        "is_new_entrant": True,
        "dropped_from_top_25": False,
    }
    candidate.update(overrides)
    return candidate


def write_triage_fixture(temp: Path, candidates: list[dict[str, Any]] | None = None) -> Path:
    candidates = candidates or [_scanner_candidate()]
    latest = temp / "latest_report.json"
    top = temp / "top_25.json"
    brain = temp / "brain_v2_top_25.json"
    diagnostics = temp / "candidate_diagnostics.json"
    watchlist = temp / "watchlist_state.json"
    outcomes = temp / "candidate_outcomes.json"
    run_log = temp / "run_log.json"
    latest.write_text(json.dumps({"top_25": candidates}), encoding="utf-8")
    latest.with_suffix(".md").write_text("# Report\n\n## Disclaimer\n\n" + DISCLAIMER, encoding="utf-8")
    top.write_text(json.dumps(candidates), encoding="utf-8")
    brain.write_text(json.dumps(candidates), encoding="utf-8")
    diagnostics.write_text(json.dumps([{"ticker": item["ticker"], "quality_status": "needs_review", "data_quality": 0.85} for item in candidates]), encoding="utf-8")
    watchlist.write_text(json.dumps({"watchlist": [{"ticker": "OLD", "company_name": "Old Co", "latest_rank": 4, "latest_brain_v2_score": 77, "latest_status": "active", "last_seen_date": "2026-05-30"}]}), encoding="utf-8")
    outcomes.write_text(json.dumps([{"selection": {"ticker": candidates[0]["ticker"]}, "outcome": {"ticker": candidates[0]["ticker"], "current_return": -0.06, "max_drawdown_since_selection": -0.12}}]), encoding="utf-8")
    run_log.write_text(json.dumps({}), encoding="utf-8")
    config = load_triage_config()
    config["input_files"].update({
        "latest_report_json": str(latest),
        "top_25_json": str(top),
        "brain_v2_top_25_json": str(brain),
        "candidate_diagnostics_json": str(diagnostics),
        "watchlist_state_json": str(watchlist),
        "candidate_outcomes_json": str(outcomes),
        "run_log_json": str(run_log),
    })
    out = temp / "triage"
    config["output"] = {
        "triage_dir": str(out),
        "latest_triage_report_json": str(out / "latest_triage_report.json"),
        "latest_triage_report_md": str(out / "latest_triage_report.md"),
        "latest_triage_summary_json": str(out / "latest_triage_summary.json"),
        "review_queue_json": str(out / "review_queue.json"),
        "watchlist_memory_json": str(out / "watchlist_memory.json"),
        "dropped_candidates_json": str(out / "dropped_candidates.json"),
    }
    path = temp / "triage_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def _scanner_candidate() -> dict[str, Any]:
    candidate = sample_candidate("TEST", 80, 82)
    candidate["brain_v2"].update({
        "brain_v2_rank": 1,
        "previous_rank": None,
        "brain_score_change": 7,
        "rank_change": 6,
        "new_entrant": True,
        "flags": {
            "breakout": {"fresh_breakout_candidate": True, "near_52_week_high": True},
            "volume": {"relative_volume_high": True},
            "earnings": {"upcoming_earnings_within_14d": True, "days_until_earnings": 7},
        },
    })
    candidate["signals"]["relative_volume_30d"] = 1.6
    return candidate
