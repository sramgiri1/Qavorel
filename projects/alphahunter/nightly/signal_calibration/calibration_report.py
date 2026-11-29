"""Reports for directional signal calibration v2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.reporting.copy_labels import humanize_flag
from projects.alphahunter.reporting.copy_simplifier import summarize_reason

from ..config import resolve_path
SIGNAL_DISCLAIMER = "These directional signals are generated for research workflow support. They do not execute trades, place orders, connect to brokers, or guarantee performance. Manual review is required before any investment decision."


def write_calibration_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    paths = {
        "calibrated_signals_json": resolve_path(output.get("calibrated_signals_json", "projects/alphahunter/output/nightly/signal_calibration/latest_calibrated_signals.json")),
        "calibrated_signals_md": resolve_path(output.get("calibrated_signals_md", "projects/alphahunter/output/nightly/signal_calibration/latest_calibrated_signals.md")),
        "calibration_summary_json": resolve_path(output.get("calibration_summary_json", "projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_summary.json")),
        "calibration_report_md": resolve_path(output.get("calibration_report_md", "projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_report.md")),
        "signal_distribution_diagnostics_json": resolve_path(output.get("signal_distribution_diagnostics_json", "projects/alphahunter/output/nightly/signal_calibration/signal_distribution_diagnostics.json")),
        "threshold_suggestions_json": resolve_path(output.get("threshold_suggestions_json", "projects/alphahunter/output/nightly/signal_calibration/threshold_suggestions.json")),
        "threshold_suggestions_md": resolve_path(output.get("threshold_suggestions_md", "projects/alphahunter/output/nightly/signal_calibration/threshold_suggestions.md")),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    path_strings = {key: str(path) for key, path in paths.items()}
    payload["output_paths"] = path_strings
    payload["summary"]["output_paths"] = path_strings
    _write_json(paths["calibrated_signals_json"], payload)
    _write_json(paths["calibration_summary_json"], payload["summary"])
    _write_json(paths["signal_distribution_diagnostics_json"], payload.get("distribution_diagnostics", {}))
    _write_json(paths["threshold_suggestions_json"], payload.get("threshold_suggestions", {}))
    paths["calibrated_signals_md"].write_text(render_calibrated_signals_markdown(payload), encoding="utf-8")
    paths["calibration_report_md"].write_text(render_calibration_report_markdown(payload), encoding="utf-8")
    paths["threshold_suggestions_md"].write_text(render_threshold_suggestions_markdown(payload.get("threshold_suggestions", {})), encoding="utf-8")
    append_calibration_summary_to_report(payload["summary"], path_strings["calibration_report_md"])
    return path_strings


def render_calibrated_signals_markdown(payload: dict[str, Any]) -> str:
    lines = ["# AlphaHunter Calibrated Directional Signals", ""]
    for signal in ["STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"]:
        rows = [record for record in payload.get("calibrated_records", []) if record.get("calibrated_signal") == signal]
        lines.extend(["", f"## {signal}", ""])
        if not rows:
            lines.append("- No candidates in this signal.")
            continue
        for row in rows:
            changed = f" changed from {row.get('original_signal')}" if row.get("signal_changed") else ""
            lines.append(f"- {row.get('ticker')}: {summarize_reason(row.get('signal_change_reason'), {'signal': row.get('calibrated_signal')})}{changed}")
            lines.append(f"  - Evidence: {row.get('positive_evidence_score')}; reliability: {row.get('data_reliability_score')}; confidence: {row.get('final_signal_confidence')}.")
            if row.get("moderate_risks"):
                lines.append("  - Watch-outs: " + ", ".join(humanize_flag(item) for item in row.get("moderate_risks", [])[:3]))
    lines.extend(["", "## Disclaimer", "", SIGNAL_DISCLAIMER, ""])
    return "\n".join(lines)


def render_calibration_report_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    distribution = summary.get("distribution", {})
    lines = [
        "# AlphaHunter Directional Signal Calibration v2",
        "",
        "## Calibration Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Records calibrated: {summary.get('candidate_count', 0)}",
        f"- Signals changed: {summary.get('signal_changed_count', 0)}",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- Healthy distribution: {distribution.get('healthy_distribution')}",
        "",
        "## Signal Distribution",
        "",
    ]
    for signal, count in distribution.get("counts", {}).items():
        ratio = distribution.get("ratios", {}).get(signal, 0)
        lines.append(f"- {signal}: {count} ({ratio:.1%})")
    diagnostics = payload.get("distribution_diagnostics", {})
    if diagnostics:
        lines.extend(["", "## Distribution Diagnostics", ""])
        lines.append(f"- Subtypes: {diagnostics.get('subtype_counts', {})}")
        lines.append(f"- Grades: {diagnostics.get('grade_counts', {})}")
        lines.append(f"- Near-BUY tickers: {', '.join(diagnostics.get('near_buy_tickers', []) or []) or 'none'}")
    lines.extend(["", "## Signal Changes", ""])
    changed = [record for record in payload.get("calibrated_records", []) if record.get("signal_changed")]
    if not changed:
        lines.append("- No signal changes were applied.")
    else:
        for record in changed:
            lines.append(f"- {record.get('ticker')}: {record.get('original_signal')} -> {record.get('calibrated_signal')} ({record.get('signal_change_reason')})")
    for signal in ["STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"]:
        lines.extend(["", f"## {signal}", ""])
        rows = [record for record in payload.get("calibrated_records", []) if record.get("calibrated_signal") == signal]
        if not rows:
            lines.append("- No candidates in this signal.")
            continue
        for record in rows[:25]:
            lines.append(f"- {record.get('ticker')}: {summarize_reason(record.get('signal_change_reason'), {'signal': record.get('calibrated_signal')})}")
            lines.append(f"  - Positive evidence: {record.get('positive_evidence_score')}; reliability: {record.get('data_reliability_score')}.")
            blockers = [humanize_flag(item) for item in record.get("severe_blockers", []) or []]
            lines.append(f"  - Blockers: {', '.join(blockers) if blockers else 'none'}.")
    lines.extend([
        "",
        "## Evidence Score Breakdown",
        "",
        *_score_lines(payload.get("calibrated_records", [])),
        "",
        "## Risk Severity Breakdown",
        "",
        *_risk_lines(payload.get("calibrated_records", [])),
        "",
        "## Data Reliability Breakdown",
        "",
        *_reliability_lines(payload.get("calibrated_records", [])),
        "",
        "## Threshold Suggestions",
        "",
        *_suggestion_lines(payload.get("threshold_suggestions", {})),
        "",
        "## Warnings",
        "",
        *_warnings(payload),
        "",
        "## Disclaimer",
        "",
        SIGNAL_DISCLAIMER,
        "",
    ])
    return "\n".join(lines)


def render_threshold_suggestions_markdown(payload: dict[str, Any]) -> str:
    lines = ["# Directional Signal Calibration Threshold Suggestions", "", f"- Auto-applied: {payload.get('auto_applied', False)}", ""]
    suggestions = payload.get("suggestions", [])
    if not suggestions:
        lines.append("- No threshold suggestions generated.")
    else:
        for item in suggestions:
            lines.append(f"- {item.get('condition')}: {item.get('suggestion')} ({item.get('config_area')})")
    lines.append("")
    return "\n".join(lines)


def append_calibration_summary_to_report(summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path("projects/alphahunter/output/nightly/latest_report.json")
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["signal_calibration_summary"] = summary
        payload["signal_calibration_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    text = md_path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Directional Signal Calibration v2",
        "",
        f"- Records calibrated: {summary.get('candidate_count', 0)}",
        f"- Signals changed: {summary.get('signal_changed_count', 0)}",
        f"- Distribution warnings: {', '.join(summary.get('distribution', {}).get('warning_flags', [])) or 'none'}",
        f"- Full calibration report: {report_path}",
        "",
    ])
    if "## Directional Signal Calibration v2" in text:
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _score_lines(records: list[dict[str, Any]]) -> list[str]:
    return [
        f"- {record.get('ticker')}: positive {record.get('positive_evidence_score')}, negative {record.get('negative_evidence_score')}, trend {record.get('trend_confirmation_score')}, catalyst {record.get('catalyst_score')}"
        for record in records[:30]
    ] or ["- No calibrated records."]


def _risk_lines(records: list[dict[str, Any]]) -> list[str]:
    return [
        f"- {record.get('ticker')}: severe {', '.join(record.get('severe_blockers', []) or []) or 'none'}; moderate {', '.join(record.get('moderate_risks', []) or []) or 'none'}"
        for record in records[:30]
    ] or ["- No risk records."]


def _reliability_lines(records: list[dict[str, Any]]) -> list[str]:
    return [
        f"- {record.get('ticker')}: reliability {record.get('data_reliability_score')}, blockers {', '.join(record.get('supporting_fields', {}).get('missing_critical_fields', []) or []) or 'none'}"
        for record in records[:30]
    ] or ["- No reliability records."]


def _suggestion_lines(payload: dict[str, Any]) -> list[str]:
    suggestions = payload.get("suggestions", [])
    return [f"- {item.get('condition')}: {item.get('suggestion')}" for item in suggestions] or ["- No threshold suggestions generated."]


def _warnings(payload: dict[str, Any]) -> list[str]:
    warnings = payload.get("warnings", [])
    return [f"- {warning}" for warning in warnings] if warnings else ["- None"]
