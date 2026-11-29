"""Render and write M19 technical performance reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.reporting.copy_labels import humanize_flag

from ..config import resolve_path


DISCLAIMER = "This technical performance report is for research workflow validation only. It does not execute trades, place orders, connect to brokers, or guarantee performance. Historical tracked outcomes do not guarantee future results."


def build_calibration_suggestions(cohorts: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    minimum = int(config.get("metrics", {}).get("minimum_completed_windows_for_suggestion", 10))
    suggestions: list[dict[str, Any]] = []
    for row in cohorts:
        completed = int(row.get("completed_count") or 0)
        if completed < minimum:
            continue
        name = str(row.get("cohort_name") or "")
        avg_return = _number(row.get("average_return"))
        avg_drawdown = _number(row.get("average_max_drawdown"))
        if "Overextended Risk" in name and avg_drawdown is not None and avg_drawdown < -0.05:
            suggestions.append(_suggestion("overextension_drawdown", row, "Consider increasing overextension risk penalty if this pattern persists."))
        if "BUY + Strong Technical Confirmation" in name and avg_return is not None and avg_return > 0.03:
            suggestions.append(_suggestion("technical_boost_candidate", row, "Consider a small future calibration boost for BUY candidates with strong technical confirmation."))
        if "SELL_REVIEW + Positive Technical Confirmation" in name and avg_return is not None and avg_return > 0:
            suggestions.append(_suggestion("sell_review_override_review", row, "Consider using positive technical confirmation as a manual SELL_REVIEW override-review flag."))
    if not suggestions:
        suggestions.append(
            {
                "suggestion_id": "limited_sample_wait",
                "suggestion_type": "limited_sample",
                "evidence_basis": "No technical cohort has enough completed windows for reliable calibration.",
                "sample_size": 0,
                "affected_labels": [],
                "suggestion": "Do not feed technical evidence into directional calibration yet. Continue collecting outcome windows.",
                "confidence": "low",
                "apply_automatically": False,
                "notes": ["M19 suggestions are advisory only."],
            }
        )
    return suggestions


def write_technical_performance_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    paths = {
        "technical_event_store_json": resolve_path(output.get("technical_event_store_json", "projects/alphahunter/output/nightly/technical_performance/technical_signal_events.json")),
        "technical_outcome_windows_json": resolve_path(output.get("technical_outcome_windows_json", "projects/alphahunter/output/nightly/technical_performance/technical_outcome_windows.json")),
        "latest_technical_performance_json": resolve_path(output.get("latest_technical_performance_json", "projects/alphahunter/output/nightly/technical_performance/latest_technical_performance.json")),
        "latest_technical_performance_md": resolve_path(output.get("latest_technical_performance_md", "projects/alphahunter/output/nightly/technical_performance/latest_technical_performance.md")),
        "latest_technical_performance_summary_json": resolve_path(output.get("latest_technical_performance_summary_json", "projects/alphahunter/output/nightly/technical_performance/latest_technical_performance_summary.json")),
        "technical_alignment_performance_json": resolve_path(output.get("technical_alignment_performance_json", "projects/alphahunter/output/nightly/technical_performance/technical_alignment_performance.json")),
        "technical_indicator_effectiveness_json": resolve_path(output.get("technical_indicator_effectiveness_json", "projects/alphahunter/output/nightly/technical_performance/technical_indicator_effectiveness.json")),
        "technical_calibration_suggestions_json": resolve_path(output.get("technical_calibration_suggestions_json", "projects/alphahunter/output/nightly/technical_performance/technical_calibration_suggestions.json")),
        "technical_calibration_suggestions_md": resolve_path(output.get("technical_calibration_suggestions_md", "projects/alphahunter/output/nightly/technical_performance/technical_calibration_suggestions.md")),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    output_paths = {key: str(path) for key, path in paths.items()}
    history_path = paths["latest_technical_performance_json"].parent / "history" / f"{_date(payload.get('generated_at'))}_technical_performance.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    output_paths["technical_performance_history_json"] = str(history_path)
    payload["output_paths"] = output_paths
    payload.setdefault("summary", {})["output_paths"] = output_paths

    paths["latest_technical_performance_json"].write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["latest_technical_performance_summary_json"].write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["latest_technical_performance_md"].write_text(render_technical_performance_markdown(payload), encoding="utf-8")
    paths["technical_alignment_performance_json"].write_text(json.dumps({"generated_at": payload.get("generated_at"), "alignment_performance": payload.get("alignment_performance", [])}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["technical_indicator_effectiveness_json"].write_text(json.dumps({"generated_at": payload.get("generated_at"), "indicator_effectiveness": payload.get("indicator_effectiveness", [])}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["technical_calibration_suggestions_json"].write_text(json.dumps({"generated_at": payload.get("generated_at"), "suggestions": payload.get("calibration_suggestions", [])}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["technical_calibration_suggestions_md"].write_text(render_suggestions_markdown(payload.get("calibration_suggestions", []), payload.get("generated_at")), encoding="utf-8")
    history_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_paths


def render_technical_performance_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    lines = [
        "# AlphaHunter Technical Performance Report",
        "",
        "## Technical Performance Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Mode: {summary.get('mode')}",
        f"- Events tracked: {summary.get('events_total', 0)}",
        f"- Events added this run: {summary.get('events_added_this_run', 0)}",
        f"- Completed windows: {summary.get('completed_windows', 0)}",
        f"- Pending windows: {summary.get('pending_windows', 0)}",
        f"- Unavailable windows: {summary.get('unavailable_windows', 0)}",
        f"- Calibration suggestions: {summary.get('calibration_suggestion_count', 0)}",
        "",
        "## Event Store Status",
        "",
        f"- Event store path: {summary.get('output_paths', {}).get('technical_event_store_json', 'n/a')}",
        "",
        "## Outcome Window Coverage",
        "",
        f"- Total windows: {summary.get('outcome_windows_total', 0)}",
        f"- Completed: {summary.get('completed_windows', 0)}",
        f"- Pending: {summary.get('pending_windows', 0)}",
        f"- Unavailable: {summary.get('unavailable_windows', 0)}",
        "",
    ]
    _cohort_section(lines, "Technical Label Performance", payload.get("cohorts", []), "technical_label")
    _cohort_section(lines, "Directional + Technical Alignment Performance", payload.get("cohorts", []), "directional_technical")
    _cohort_section(lines, "Technical Risk Performance", payload.get("cohorts", []), "technical_risk")
    _cohort_section(lines, "Sector + Technical Performance", payload.get("cohorts", []), "sector_technical")
    lines.extend(["", "## Indicator Effectiveness", ""])
    for row in payload.get("indicator_effectiveness", [])[:25]:
        metrics = row.get("metrics", {})
        lines.append(f"- {humanize_flag(row.get('indicator_flag'))} / {humanize_flag(row.get('window_name'))}: completed {metrics.get('completed_count', 0)}, avg return {_fmt(metrics.get('average_return'))}, hit rate {_fmt(metrics.get('hit_rate'))}.")
    lines.extend(["", "## Pending Windows", ""])
    if summary.get("pending_windows", 0):
        lines.append(f"- {summary.get('pending_windows')} windows are pending future prices.")
    else:
        lines.append("- No pending windows.")
    lines.extend(["", "## Limited Sample Warnings", ""])
    warnings = summary.get("limited_sample_warnings", [])
    if warnings:
        for warning in warnings[:25]:
            lines.append(f"- {warning}")
    else:
        lines.append("- None.")
    lines.extend(["", "## Calibration Suggestions", ""])
    for suggestion in payload.get("calibration_suggestions", []):
        lines.append(f"- {humanize_flag(suggestion.get('suggestion_id'))}: {suggestion.get('suggestion')} Apply automatically: {suggestion.get('apply_automatically')}.")
    lines.extend(["", "## No Provider Calls Confirmation", "", f"- Provider calls made: {summary.get('provider_calls_made', 0)}", f"- FMP calls made: {summary.get('fmp_calls_made', 0)}", f"- Local-only mode: {summary.get('local_only_mode', True)}"])
    lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
    return "\n".join(lines)


def render_suggestions_markdown(suggestions: list[dict[str, Any]], generated_at: Any) -> str:
    lines = ["# AlphaHunter Technical Calibration Suggestions", "", f"- Generated at: {generated_at}", ""]
    for item in suggestions:
        lines.append(f"- {item.get('suggestion_id')}: {item.get('suggestion')} Sample size: {item.get('sample_size')}. Confidence: {item.get('confidence')}. Apply automatically: {item.get('apply_automatically')}.")
    lines.append("")
    return "\n".join(lines)


def build_summary(
    generated_at: str,
    config: dict[str, Any],
    events: list[dict[str, Any]],
    events_added: int,
    windows: list[dict[str, Any]],
    cohorts: list[dict[str, Any]],
    alignment: list[dict[str, Any]],
    effectiveness: list[dict[str, Any]],
    suggestions: list[dict[str, Any]],
    warnings: list[str],
    errors: list[str],
) -> dict[str, Any]:
    completed = [row for row in windows if row.get("status") == "completed"]
    pending = [row for row in windows if row.get("status") == "pending"]
    unavailable = [row for row in windows if row.get("status") == "unavailable"]
    completed_cohorts = [row for row in cohorts if row.get("completed_count")]
    strongest = max(completed_cohorts, key=lambda row: _number(row.get("average_return")) or -999, default={})
    weakest = min(completed_cohorts, key=lambda row: _number(row.get("average_return")) or 999, default={})
    drawdown = min(completed_cohorts, key=lambda row: _number(row.get("average_max_drawdown")) or 999, default={})
    limited = [f"{row.get('cohort_name')} / {row.get('window_name')}: sample too small" for row in cohorts if row.get("limited_sample_warning")][:50]
    return {
        "generated_at": generated_at,
        "technical_performance_system_name": config.get("technical_performance_system_name", "alphahunter_m19_technical_signal_outcome_tracking"),
        "enabled": bool(config.get("enabled", True)),
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "events_total": len(events),
        "events_added_this_run": events_added,
        "outcome_windows_total": len(windows),
        "completed_windows": len(completed),
        "pending_windows": len(pending),
        "unavailable_windows": len(unavailable),
        "technical_label_cohort_count": sum(1 for row in cohorts if row.get("cohort_type") == "technical_label"),
        "alignment_cohort_count": len(alignment),
        "indicator_effectiveness_count": len(effectiveness),
        "strongest_completed_cohort": strongest.get("cohort_name"),
        "weakest_completed_cohort": weakest.get("cohort_name"),
        "largest_drawdown_cohort": drawdown.get("cohort_name"),
        "limited_sample_warnings": limited,
        "calibration_suggestion_count": len(suggestions),
        "warnings": warnings,
        "errors": errors,
    }


def _suggestion(kind: str, row: dict[str, Any], text: str) -> dict[str, Any]:
    return {
        "suggestion_id": f"{kind}_{row.get('window_name')}",
        "suggestion_type": kind,
        "evidence_basis": f"{row.get('cohort_name')} {row.get('window_name')} avg_return={row.get('average_return')} avg_drawdown={row.get('average_max_drawdown')}",
        "sample_size": int(row.get("completed_count") or 0),
        "affected_labels": [str(row.get("cohort_name"))],
        "suggestion": text,
        "confidence": "medium",
        "apply_automatically": False,
        "notes": ["M19 does not apply suggestions automatically."],
    }


def _cohort_section(lines: list[str], title: str, cohorts: list[dict[str, Any]], cohort_type: str) -> None:
    lines.extend(["", f"## {title}", ""])
    rows = [row for row in cohorts if row.get("cohort_type") == cohort_type]
    if not rows:
        lines.append("- None.")
        return
    for row in rows[:25]:
        lines.append(f"- {row.get('cohort_name')} / {humanize_flag(row.get('window_name'))}: completed {row.get('completed_count', 0)}, pending {row.get('pending_count', 0)}, avg return {_fmt(row.get('average_return'))}, hit rate {_fmt(row.get('hit_rate'))}.")


def _fmt(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"{number:.2%}"


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _date(value: Any) -> str:
    text = str(value or "")
    if len(text) >= 10:
        return text[:10]
    return datetime.now(timezone.utc).date().isoformat()
