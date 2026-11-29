from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config
from projects.alphahunter.nightly.report import DISCLAIMER
from projects.alphahunter.nightly.types import ScannerResult


def sample_candidate(ticker: str = "TEST", score: float = 80.0, brain_score: float = 82.0) -> dict[str, Any]:
    return {
        "ticker": ticker,
        "company_name": f"{ticker} Systems",
        "score": score,
        "confidence": 0.8,
        "signals": {
            "latest_price": 10.0,
            "latest_price_date": "2026-05-29",
            "sector": "Technology",
            "industry": "Software",
            "provider_quality_band": "high",
            "primary_provider": "mock",
            "price_above_50dma": True,
            "price_above_200dma": True,
        },
        "brain_v2": {
            "brain_v2_score": brain_score,
            "positive_drivers": ["momentum_confirmation"],
            "negative_drivers": [],
        },
        "risk_flags": ["partial_data_fetch_warning"],
        "missing_data": [],
        "tailwind": {"category": "datacenter", "strength": "moderate"},
        "reasons": ["Ranked by scanner score."],
    }


def price_rows(start: float = 10.0, count: int = 8) -> list[dict[str, Any]]:
    rows = [{"date": "2026-05-29", "adjusted_close": start, "close": start, "provider": "mock"}]
    for index in range(1, count):
        price = start + index
        rows.append({"date": f"2026-06-{index:02d}", "adjusted_close": price, "close": price, "provider": "mock"})
    return rows


def write_outcome_fixture(temp: Path, candidates: list[dict[str, Any]] | None = None) -> Path:
    candidates = candidates or [sample_candidate()]
    latest = temp / "latest_report.json"
    top = temp / "top_25.json"
    brain = temp / "brain_v2_top_25.json"
    brain_summary = temp / "brain_v2_summary.json"
    diagnostics = temp / "candidate_diagnostics.json"
    watchlist = temp / "watchlist_state.json"
    run_log = temp / "run_log.json"
    latest.write_text(json.dumps({"top_25": candidates}), encoding="utf-8")
    latest.with_suffix(".md").write_text("# Report\n\n## Disclaimer\n\n" + DISCLAIMER, encoding="utf-8")
    top.write_text(json.dumps(candidates), encoding="utf-8")
    brain.write_text(json.dumps(candidates), encoding="utf-8")
    brain_summary.write_text(json.dumps({}), encoding="utf-8")
    diagnostics.write_text(json.dumps([{"ticker": item["ticker"], "quality_status": "reasonable_candidate"} for item in candidates]), encoding="utf-8")
    watchlist.write_text(json.dumps({}), encoding="utf-8")
    run_log.write_text(json.dumps({}), encoding="utf-8")
    config = load_outcome_config()
    config["input_files"].update({
        "latest_report_json": str(latest),
        "top_25_json": str(top),
        "brain_v2_top_25_json": str(brain),
        "brain_v2_summary_json": str(brain_summary),
        "candidate_diagnostics_json": str(diagnostics),
        "watchlist_state_json": str(watchlist),
        "run_log_json": str(run_log),
    })
    config["output"] = {
        "outcome_dir": str(temp / "outcomes"),
        "candidate_outcomes_file": str(temp / "outcomes" / "candidate_outcomes.json"),
        "selection_history_file": str(temp / "outcomes" / "selection_history.json"),
        "latest_outcome_report_json": str(temp / "outcomes" / "latest_outcome_report.json"),
        "latest_outcome_report_md": str(temp / "outcomes" / "latest_outcome_report.md"),
        "latest_outcome_summary_json": str(temp / "outcomes" / "latest_outcome_summary.json"),
    }
    config_path = temp / "outcome_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path


def fake_scanner_result(temp: Path) -> ScannerResult:
    return ScannerResult(
        generated_at="2026-05-30T12:00:00Z",
        config_used={},
        tickers_loaded=0,
        tickers_scanned=0,
        passed_filters=0,
        failed_filters=0,
        failures=[],
        filtered_out=[],
        all_scored_candidates=[],
        top_25=[sample_candidate()],
        output_paths={"latest_report_json": str(temp / "latest_report.json")},
        disclaimer=DISCLAIMER,
    )
