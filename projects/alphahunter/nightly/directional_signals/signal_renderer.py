"""Render and persist M15 directional signal reports."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from projects.alphahunter.reporting.cell_renderers import markdown_signal_reason
from projects.alphahunter.reporting.copy_labels import humanize_flag
from projects.alphahunter.reporting.copy_simplifier import manual_checks_to_bullets

from ..config import resolve_path
from .signal_priority import PRIORITY_ORDER, count_signals
from .signal_safety import SIGNAL_DISCLAIMER


def build_summary(
    generated_at: str,
    config: dict[str, Any],
    enabled: bool,
    explicit_opt_in_detected: bool,
    signals: list[dict[str, Any]],
    warnings: list[str],
    errors: list[str],
) -> dict[str, Any]:
    counts = count_signals(signals)
    summary = {
        "generated_at": generated_at,
        "signal_system_name": config.get("signal_system_name", "alphahunter_m15_directional_signal_engine"),
        "enabled": enabled,
        "explicit_opt_in_detected": explicit_opt_in_detected,
        "candidate_count": len(signals),
        "signal_counts": counts,
        "manual_confirmation_required": True,
        "no_trade_execution": True,
        "no_broker_integration": True,
        "warnings": warnings,
        "errors": errors,
        "output_paths": {},
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_avoided_due_to_local_mode": True,
        "cache_only_mode": True,
    }
    for signal in PRIORITY_ORDER:
        summary[f"{signal.lower()}_count"] = counts.get(signal, 0)
    return summary


def write_signal_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config["output"]
    signals_json = resolve_path(output["signals_json"])
    paths = {
        "signals_json": signals_json,
        "signals_md": resolve_path(output["signals_md"]),
        "signal_summary_json": resolve_path(output["signal_summary_json"]),
        "input_diagnostics_json": resolve_path(output.get("input_diagnostics_json", str(signals_json.parent / "directional_signal_input_diagnostics.json"))),
        "input_diagnostics_md": resolve_path(output.get("input_diagnostics_md", str(signals_json.parent / "directional_signal_input_diagnostics.md"))),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    path_strings = {key: str(path) for key, path in paths.items()}
    payload["summary"]["output_paths"] = path_strings
    _write_json(paths["signals_json"], payload)
    _write_json(paths["signal_summary_json"], payload["summary"])
    _write_json(paths["input_diagnostics_json"], payload.get("input_diagnostics", []))
    paths["signals_md"].write_text(render_signal_markdown(payload), encoding="utf-8")
    paths["input_diagnostics_md"].write_text(render_input_diagnostics_markdown(payload), encoding="utf-8")
    append_signal_summary_to_report(config.get("input_files", {}).get("latest_report_json"), payload["summary"], str(paths["signals_md"]))
    return path_strings


def render_signal_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    signals = payload.get("signals", [])
    lines = [
        "# AlphaHunter Directional Signals",
        "",
        "## Directional Signals Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Directional Signals: {'Enabled' if payload.get('enabled') else 'Disabled'}",
        f"- Explicit opt-in detected: {summary.get('explicit_opt_in_detected')}",
        f"- Candidates evaluated: {summary.get('candidate_count', 0)}",
        f"- Provider calls allowed: {summary.get('provider_calls_allowed', False)}",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- Calibration v2: {'Enabled' if summary.get('calibration_v2', {}).get('enabled') else 'Disabled'}",
        "",
        "## Mode Status",
        "",
        f"- Manual confirmation required: {summary.get('manual_confirmation_required')}",
        f"- No trade execution: {summary.get('no_trade_execution')}",
        f"- No broker integration: {summary.get('no_broker_integration')}",
    ]
    for signal in ["STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"]:
        lines.extend(["", f"## {signal}", ""])
        rows = [record for record in signals if record.get("signal") == signal]
        lines.extend(_signal_lines(rows))
    lines.extend([
        "",
        "## Manual Checks Required",
        "",
        *_manual_check_lines(signals),
        "",
        "## Blocking Issues",
        "",
        *_blocking_lines(signals),
        "",
        "## Signal Counts",
        "",
        *[f"- {signal}: {summary.get('signal_counts', {}).get(signal, 0)}" for signal in PRIORITY_ORDER],
        "",
        "## Missing Context / Warnings",
        "",
        *[f"- Warning: {warning}" for warning in summary.get("warnings", [])[:20]],
        *[f"- Error: {error}" for error in summary.get("errors", [])[:20]],
        "",
        "## Disclaimer",
        "",
        SIGNAL_DISCLAIMER,
        "",
    ])
    return "\n".join(lines)


def render_input_diagnostics_markdown(payload: dict[str, Any]) -> str:
    diagnostics = payload.get("input_diagnostics", [])
    if not isinstance(diagnostics, list):
        diagnostics = []
    hydrated = [item for item in diagnostics if item.get("candidate_record_complete")]
    sparse = [item for item in diagnostics if item.get("final_signal") == "SPARSE_ONLY_NOT_CLASSIFIED"]
    blocked = [item for item in diagnostics if item.get("final_signal") == "DATA_BLOCKED"]
    missing_counts: dict[str, int] = {}
    blocked_reasons: dict[str, int] = {}
    for item in diagnostics:
        for field in item.get("missing_critical_fields", []) + item.get("missing_noncritical_fields", []):
            missing_counts[str(field)] = missing_counts.get(str(field), 0) + 1
        reason = item.get("data_blocked_reason")
        if reason and item.get("final_signal") == "DATA_BLOCKED":
            blocked_reasons[str(reason)] = blocked_reasons.get(str(reason), 0) + 1
    lines = [
        "# Directional Signal Input Diagnostics",
        "",
        "## Summary",
        "",
        f"- Total records inspected: {len(diagnostics)}",
        f"- Hydrated candidates: {len(hydrated)}",
        f"- Sparse-only records: {len(sparse)}",
        f"- DATA_BLOCKED count: {len(blocked)}",
        f"- Provider calls allowed: {payload.get('provider_calls_allowed', False)}",
        f"- Provider calls made: {payload.get('provider_calls_made', 0)}",
        f"- Local-only mode: {payload.get('cache_only_mode', True)}",
        "",
        "## DATA_BLOCKED Reasons",
        "",
        *[f"- {reason}: {count}" for reason, count in sorted(blocked_reasons.items(), key=lambda item: item[1], reverse=True)[:20]],
        *(["- None"] if not blocked_reasons else []),
        "",
        "## Top Missing Fields",
        "",
        *[f"- {field}: {count}" for field, count in sorted(missing_counts.items(), key=lambda item: item[1], reverse=True)[:20]],
        *(["- None"] if not missing_counts else []),
        "",
        "## Likely Stale Or Join Issues",
        "",
    ]
    if sparse:
        lines.extend(f"- {item.get('ticker')}: {item.get('data_blocked_reason')}" for item in sparse[:30])
    else:
        lines.append("- No sparse-only records were found.")
    lines.extend([
        "",
        "## Candidate Diagnostics",
        "",
    ])
    for item in diagnostics[:120]:
        sources = ", ".join(item.get("source_found_in", []) or [])
        missing = ", ".join(item.get("missing_critical_fields", []) + item.get("missing_noncritical_fields", []))
        lines.append(
            f"- {item.get('ticker')}: signal={item.get('final_signal')}, score={item.get('score_value')}, "
            f"confidence={item.get('confidence_value')}, sources={sources or 'none'}, missing={missing or 'none'}"
        )
    lines.append("")
    return "\n".join(lines)


def append_signal_summary_to_report(report_json_path: str | Path | None, summary: dict[str, Any], report_path: str) -> None:
    if not report_json_path:
        return
    json_path = resolve_path(report_json_path)
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["directional_signal_summary"] = summary
        payload["directional_signal_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = json_path.with_suffix(".md")
    if not markdown_path.exists():
        return
    text = markdown_path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Directional Signals",
        "",
        "- Mode status: Enabled",
        f"- STRONG_BUY: {summary.get('strong_buy_count', 0)}",
        f"- BUY: {summary.get('buy_count', 0)}",
        f"- WATCH: {summary.get('watch_count', 0)}",
        f"- HOLD: {summary.get('hold_count', 0)}",
        f"- SELL_REVIEW: {summary.get('sell_review_count', 0)}",
        f"- SELL: {summary.get('sell_count', 0)}",
        f"- AVOID: {summary.get('avoid_count', 0)}",
        f"- NEEDS_REVIEW: {summary.get('needs_review_count', 0)}",
        f"- DATA_BLOCKED: {summary.get('data_blocked_count', 0)}",
        f"- Full directional signal report: {report_path}",
        "",
    ])
    if "## Directional Signals" in text:
        text = re.sub(r"## Directional Signals\n.*?(?=\n## |\Z)", section.rstrip() + "\n", text, flags=re.DOTALL)
        markdown_path.write_text(text, encoding="utf-8")
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    markdown_path.write_text(text, encoding="utf-8")


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _signal_lines(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return ["- No candidates in this signal."]
    lines = []
    for row in rows[:20]:
        if row.get("signal_changed"):
            lines.append(f"- {row.get('ticker')}: signal changed from {row.get('original_signal')}.")
        lines.extend(markdown_signal_reason(row))
        if row.get("calibration_v2_enabled"):
            lines.append(f"  - Evidence: {row.get('positive_evidence_score')}; reliability: {row.get('data_reliability_score')}; grade: {row.get('signal_grade') or 'n/a'}.")
    return lines


def _manual_check_lines(signals: list[dict[str, Any]]) -> list[str]:
    rows = []
    for signal in signals[:20]:
        checks = manual_checks_to_bullets(signal.get("manual_checks_required"), max_items=3)
        rows.append(f"- {signal.get('ticker')}:")
        rows.extend(f"  - {check}" for check in checks)
    return rows or ["- No manual checks recorded."]


def _blocking_lines(signals: list[dict[str, Any]]) -> list[str]:
    rows = []
    for signal in signals:
        issues = signal.get("blocking_issues") or []
        if issues:
            rows.append(f"- {signal.get('ticker')}:")
            rows.extend(f"  - {humanize_flag(issue)}." for issue in issues[:4])
    return rows or ["- No blocking issues recorded."]
