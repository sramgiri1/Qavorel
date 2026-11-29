"""Runner integration for M19 technical performance tracking."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .technical_alignment_analysis import analyze_alignment_performance
from .technical_cohorts import evaluate_cohorts
from .technical_event_store import update_event_store
from .technical_indicator_effectiveness import analyze_indicator_effectiveness
from .technical_outcome_tracker import track_outcome_windows, write_outcome_windows
from .technical_performance_config import load_technical_performance_config
from .technical_performance_report import build_calibration_suggestions, build_summary, write_technical_performance_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_technical_performance(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_technical_performance_config(config_path)
    generated_at = utc_now()
    warnings: list[str] = []
    errors: list[str] = []
    store_result = update_event_store(config, generated_at)
    warnings.extend(store_result.get("warnings", []))
    events = store_result.get("events", [])
    outcome_windows = track_outcome_windows(events, config)
    outcome_path = write_outcome_windows(outcome_windows, config)
    cohorts = evaluate_cohorts(events, outcome_windows, config)
    alignment = analyze_alignment_performance(events, outcome_windows, config)
    effectiveness = analyze_indicator_effectiveness(events, outcome_windows, config)
    suggestions = build_calibration_suggestions(cohorts, config)
    summary = build_summary(generated_at, config, events, store_result.get("events_added", 0), outcome_windows, cohorts, alignment, effectiveness, suggestions, warnings, errors)
    payload = {
        "generated_at": generated_at,
        "technical_performance_system_name": config.get("technical_performance_system_name", "alphahunter_m19_technical_signal_outcome_tracking"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "events": events,
        "outcome_windows": outcome_windows,
        "cohorts": cohorts,
        "alignment_performance": alignment,
        "indicator_effectiveness": effectiveness,
        "calibration_suggestions": suggestions,
        "summary": summary,
        "warnings": warnings,
        "errors": errors,
    }
    output_paths = write_technical_performance_outputs(payload, config)
    output_paths["technical_outcome_windows_json"] = outcome_path
    payload["output_paths"] = output_paths
    _append_to_latest_report(summary, output_paths.get("latest_technical_performance_md", ""))
    return payload


def write_technical_performance_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_technical_performance_config(config_path)
    path = resolve_path(config.get("output", {}).get("latest_technical_performance_summary_json", "projects/alphahunter/output/nightly/technical_performance/latest_technical_performance_summary.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "errors": [f"{type(error).__name__}: {error}"],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _append_to_latest_report(summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path("projects/alphahunter/output/nightly/latest_report.json")
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["technical_performance_summary"] = summary
        payload["technical_performance_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    text = md_path.read_text(encoding="utf-8")
    if "## Technical Performance Snapshot" in text:
        return
    if summary.get("completed_windows", 0):
        body = [
            "## Technical Performance Snapshot",
            "",
            f"- Events tracked: {summary.get('events_total', 0)}",
            f"- Completed windows: {summary.get('completed_windows', 0)}",
            f"- Pending windows: {summary.get('pending_windows', 0)}",
            f"- Best completed cohort: {summary.get('strongest_completed_cohort') or 'n/a'}",
            f"- Worst completed cohort: {summary.get('weakest_completed_cohort') or 'n/a'}",
            f"- Calibration suggestions: {summary.get('calibration_suggestion_count', 0)}",
            f"- Full technical performance report: {report_path}",
            "",
        ]
    else:
        body = [
            "## Technical Performance Snapshot",
            "",
            "- Technical performance tracking is warming up. No completed forward windows yet.",
            f"- Events tracked: {summary.get('events_total', 0)}",
            f"- Pending windows: {summary.get('pending_windows', 0)}",
            f"- Full technical performance report: {report_path}",
            "",
        ]
    marker = "## Disclaimer"
    section = "\n".join(body)
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")
