"""Post-scan integration for M6 outcome tracking."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .cohort_analysis import build_cohort_summaries, write_cohort_outputs
from .outcome_calculator import calculate_outcomes
from .outcome_config import load_outcome_config
from .outcome_report import append_summary_to_nightly_report, build_outcome_summary, write_outcome_outputs
from .outcome_store import OutcomeStore
from .price_tracker import PriceTracker
from .risk_outcome_analysis import build_risk_outcome_summary
from .selection_recorder import load_candidate_diagnostics, load_current_candidates, record_selections
from .signal_attribution import build_signal_attribution
from .tailwind_outcome_analysis import build_tailwind_outcome_summary


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_outcome_tracking(config_path: str | Path | None = None, *, reset_store: bool = False, price_tracker: PriceTracker | None = None) -> dict[str, Any]:
    config = load_outcome_config(config_path)
    generated_at = utc_now()
    store = OutcomeStore(config)
    reset_backups = store.reset() if reset_store else []
    state = store.load()
    candidates = load_current_candidates(config)
    diagnostics = load_candidate_diagnostics(config)
    selections = record_selections(candidates, diagnostics, config, generated_at)
    outcome_records, selection_history, new_selections = store.add_or_update_selections(state, selections, generated_at)
    tracker = price_tracker or PriceTracker(config.get("input_files", {}).get("provider_config_file"))
    updated_records = calculate_outcomes(outcome_records, candidates, tracker, config, generated_at)
    store.write(updated_records, selection_history)
    summary = build_outcome_summary(updated_records, new_selections, generated_at, config.get("outcome_tracker_name", "alphahunter_m6_outcome_tracker"))
    summary["warnings"].extend(state.warnings + tracker.warnings + ([f"reset outcome store backups: {reset_backups}"] if reset_backups else []))
    cohort_summary = build_cohort_summaries(updated_records, config)
    signal_attribution = build_signal_attribution(updated_records, config.get("analysis", {}).get("winner_threshold", 0.0))
    risk_summary = build_risk_outcome_summary(updated_records, config.get("analysis", {}).get("winner_threshold", 0.0), config.get("analysis", {}).get("minimum_completed_outcomes_for_summary", 5))
    tailwind_summary = build_tailwind_outcome_summary(updated_records, config.get("analysis", {}).get("winner_threshold", 0.0), config.get("analysis", {}).get("minimum_completed_outcomes_for_summary", 5))
    payload = {
        "generated_at": generated_at,
        "tracker_name": config.get("outcome_tracker_name", "alphahunter_m6_outcome_tracker"),
        "new_selections": new_selections,
        "candidate_outcomes": updated_records,
        "summary": summary,
        "cohort_summary": cohort_summary,
        "signal_attribution": signal_attribution,
        "risk_outcome_summary": risk_summary,
        "tailwind_outcome_summary": tailwind_summary,
        "warnings": summary["warnings"],
        "errors": [],
        "output_paths": {},
    }
    output_paths = write_outcome_outputs(payload, config)
    output_paths.update(write_cohort_outputs(cohort_summary, config))
    output_paths["candidate_outcomes"] = str(store.candidate_outcomes_path)
    output_paths["selection_history"] = str(store.selection_history_path)
    payload["output_paths"] = output_paths
    _rewrite_latest_report(payload, config, output_paths)
    update_run_log(config, "success", output_paths, None, summary)
    return payload


def write_outcome_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_outcome_config(config_path)
    output_dir = resolve_path(config["output"]["outcome_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "latest_outcome_report.json"
    payload = {"generated_at": utc_now(), "status": "failed", "errors": [f"{type(error).__name__}: {error}"]}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    update_run_log(config, "failed", {"latest_outcome_report_json": str(path)}, str(error), {})
    return path


def update_run_log(config: dict[str, Any], status: str, paths: dict[str, str], error: str | None, summary: dict[str, Any]) -> None:
    run_log_path = config.get("input_files", {}).get("run_log_json")
    if not run_log_path:
        return
    path = resolve_path(run_log_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {}
    payload["outcomes"] = {
        "status": status,
        "output_paths": paths,
        "summary": summary,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _rewrite_latest_report(payload: dict[str, Any], config: dict[str, Any], output_paths: dict[str, str]) -> None:
    if not config.get("integration", {}).get("include_outcome_summary_in_nightly_report", True):
        return
    report_path_value = config.get("input_files", {}).get("latest_report_json", "")
    if not report_path_value:
        return
    report_path = resolve_path(report_path_value)
    markdown_path = str(report_path.with_suffix(".md"))
    append_summary_to_nightly_report(markdown_path, payload["summary"], output_paths.get("latest_outcome_report_md", ""))
    if report_path.exists():
        try:
            report_payload = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        report_payload["outcome_summary"] = payload["summary"]
        report_payload["outcome_report_path"] = output_paths.get("latest_outcome_report_md", "")
        report_path.write_text(json.dumps(report_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
