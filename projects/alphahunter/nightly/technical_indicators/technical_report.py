"""Render and write M18 technical indicator reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.reporting.copy_simplifier import technical_reason_to_bullets

from ..config import resolve_path
from .technical_alignment import build_technical_directional_alignment, write_alignment_outputs


DISCLAIMER = "This technical indicator report is for research workflow support only. Technical indicators are confirmation inputs, not standalone buy or sell rules. The report does not execute trades or place orders."


def write_technical_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    indicators_path = resolve_path(output.get("technical_indicators_json", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_indicators.json"))
    signals_path = resolve_path(output.get("technical_signals_json", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json"))
    summary_path = resolve_path(output.get("technical_summary_json", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_summary.json"))
    report_path = resolve_path(output.get("technical_report_md", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_report.md"))
    for path in (indicators_path, signals_path, summary_path, report_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    history_paths = _apply_snapshot_history(payload, output, signals_path)
    output_for_alignment = dict(output)
    output_for_alignment.setdefault("technical_directional_alignment_json", str(report_path.parent / "latest_technical_directional_alignment.json"))
    output_for_alignment.setdefault("technical_directional_alignment_md", str(report_path.parent / "latest_technical_directional_alignment.md"))
    alignment_config = {**config, "output": output_for_alignment}
    alignment_payload = build_technical_directional_alignment(payload.get("composites", []), alignment_config, payload.get("generated_at"))
    alignment_paths = write_alignment_outputs(alignment_payload, alignment_config)
    payload["technical_directional_alignment"] = alignment_payload

    output_paths = {
        "technical_indicators_json": str(indicators_path),
        "technical_signals_json": str(signals_path),
        "technical_summary_json": str(summary_path),
        "technical_report_md": str(report_path),
        **alignment_paths,
        **history_paths,
    }
    payload["output_paths"] = output_paths
    summary = payload.setdefault("summary", {})
    summary["output_paths"] = output_paths
    summary["technical_directional_conflict_count"] = alignment_payload.get("technical_directional_conflict_count", 0)
    summary["alignment_category_counts"] = alignment_payload.get("category_counts", {})
    summary["history_available"] = any(item.get("history_available") for item in payload.get("composites", []))
    _augment_summary_counts(summary, payload.get("composites", []))

    indicators_path.write_text(json.dumps({"generated_at": payload.get("generated_at"), "indicators": payload.get("indicators", [])}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    signals_path.write_text(
        json.dumps(
            {
                "generated_at": payload.get("generated_at"),
                "signals": payload.get("signals", []),
                "composites": payload.get("composites", []),
                "technical_directional_alignment_path": alignment_paths.get("technical_directional_alignment_json"),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path.write_text(render_technical_markdown(payload), encoding="utf-8")
    return output_paths


def render_technical_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    composites = payload.get("composites", [])
    alignment = payload.get("technical_directional_alignment", {})
    lines = [
        "# AlphaHunter Technical Indicator Report",
        "",
        "## Technical Indicator Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Mode: {summary.get('mode', payload.get('mode', 'shadow'))}",
        f"- ta available: {summary.get('ta_available')}",
        f"- ta version: {summary.get('ta_version') or 'n/a'}",
        f"- Candidates requested: {summary.get('candidates_requested', 0)}",
        f"- Candidates processed: {summary.get('candidates_processed', 0)}",
        f"- Strong clean confirmations: {summary.get('strong_clean_confirmation_count', 0)}",
        f"- Positive with risk: {summary.get('positive_with_risk_count', 0)}",
        f"- Overextended risk: {summary.get('overextended_risk_count', 0)}",
        f"- Technical/directional conflicts: {summary.get('technical_directional_conflict_count', 0)}",
        "",
        "## Shadow Mode Status",
        "",
        "- Shadow mode is active. Technical confirmation is reported but does not change Brain v2, Directional Signals, Alerts, Calibration, or Backtest logic.",
        "",
        "## No Provider Calls Confirmation",
        "",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- FMP calls made: {summary.get('fmp_calls_made', 0)}",
        f"- Local-only mode: {summary.get('local_only_mode', True)}",
        "",
    ]
    _extend_rows(lines, "Clean Strong Confirmations", [row for row in composites if row.get("technical_confirmation_label") == "Strong Technical Confirmation" and row.get("technical_confirmation_subtype") == "Clean"])
    _extend_rows(lines, "Strong / Positive Confirmations With Risk", [row for row in composites if row.get("technical_confirmation_subtype") == "With Risk"])
    _extend_rows(lines, "Overextended Risk Detail", _rows_for_label(composites, "Overextended Risk"))
    _extend_rows(lines, "Mixed Technical Setups", _rows_for_label(composites, "Mixed Technical Setup"))
    _extend_rows(lines, "Weak Technical Setups", _rows_for_label(composites, "Weak Technical Setup"))
    _extend_rows(lines, "Deterioration Risk", _rows_for_label(composites, "Deterioration Risk"))

    lines.extend(["", "## Technical vs Directional Alignment", ""])
    if not alignment.get("alignments"):
        lines.append("- No directional alignment rows were available.")
    else:
        for row in alignment.get("alignments", [])[:50]:
            lines.append(
                f"- {row.get('ticker')}: {row.get('directional_signal')} + "
                f"{row.get('technical_label')} {row.get('technical_subtype') or ''} = "
                f"{row.get('alignment_category')}."
            )
    lines.extend(["", "## Technical Snapshot History", ""])
    if summary.get("history_available"):
        for row in composites[:50]:
            if row.get("history_available"):
                lines.append(
                    f"- {row.get('ticker')}: composite change {row.get('technical_composite_change')}, "
                    f"label changed {row.get('label_changed')}, risk increased {row.get('risk_increased')}."
                )
    else:
        lines.append("- No prior technical snapshot was available; current run has been saved for future comparison.")
    if payload.get("errors"):
        lines.extend(["", "## Indicator Errors", ""])
        for error in payload.get("errors", [])[:50]:
            lines.append(f"- {error}")
    if payload.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        for warning in payload.get("warnings", [])[:50]:
            lines.append(f"- {warning}")
    lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
    return "\n".join(lines)


def _extend_rows(lines: list[str], title: str, rows: list[dict[str, Any]]) -> None:
    lines.extend(["", f"## {title}", ""])
    if not rows:
        lines.append("- None.")
        return
    for item in rows[:25]:
        subtype = item.get("technical_confirmation_subtype")
        subtype_text = f" - {subtype}" if subtype else ""
        lines.extend(
            [
                f"### {item.get('ticker')} - {item.get('technical_confirmation_label')}{subtype_text}",
                "",
                "Scores:",
                f"- Composite: {item.get('technical_composite_score')}",
                f"- Trend: {item.get('trend_score')}",
                f"- Momentum: {item.get('momentum_score')}",
                f"- Volume: {item.get('volume_confirmation_score')}",
                f"- Volatility risk: {item.get('volatility_risk_score')}",
                "",
                "What it means:",
            ]
        )
        bullets = technical_reason_to_bullets(item.get("technical_signal_summary"), max_items=5)
        lines.extend(f"- {bullet}" for bullet in bullets[:3])
        watchouts = technical_reason_to_bullets(item.get("technical_signal_summary") or item.get("technical_conflict_summary"), max_items=5)
        if watchouts:
            lines.extend(["", "Watch-outs:"])
            lines.extend(f"- {bullet}" for bullet in watchouts[:4])
        if item.get("technical_conflict_summary"):
            lines.extend(["", "Technical / directional conflict:", f"- {item.get('technical_conflict_summary')}"])
        lines.append("")


def _rows_for_label(rows: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    return [row for row in rows if row.get("technical_confirmation_label") == label]


def _apply_snapshot_history(payload: dict[str, Any], output: dict[str, Any], signals_path: Path) -> dict[str, str]:
    history_dir = resolve_path(output.get("technical_history_dir", str(signals_path.parent / "history")))
    history_dir.mkdir(parents=True, exist_ok=True)
    today = _date_from_generated_at(payload.get("generated_at"))
    previous = _load_previous_snapshot(history_dir, today)
    previous_by_ticker = {
        str(item.get("ticker", "")).upper(): item
        for item in previous.get("composites", [])
        if isinstance(item, dict) and item.get("ticker")
    }
    for item in payload.get("composites", []):
        prior = previous_by_ticker.get(str(item.get("ticker", "")).upper())
        if not prior:
            item["history_available"] = False
            continue
        item["history_available"] = True
        item["technical_composite_change"] = _delta(item.get("technical_composite_score"), prior.get("technical_composite_score"))
        item["trend_score_change"] = _delta(item.get("trend_score"), prior.get("trend_score"))
        item["momentum_score_change"] = _delta(item.get("momentum_score"), prior.get("momentum_score"))
        item["volume_score_change"] = _delta(item.get("volume_confirmation_score"), prior.get("volume_confirmation_score"))
        item["volatility_risk_change"] = _delta(item.get("volatility_risk_score"), prior.get("volatility_risk_score"))
        item["label_changed"] = item.get("technical_confirmation_label") != prior.get("technical_confirmation_label")
        item["risk_increased"] = (_number(item.get("volatility_risk_score")) or 0) > (_number(prior.get("volatility_risk_score")) or 0)
        item["risk_decreased"] = (_number(item.get("volatility_risk_score")) or 0) < (_number(prior.get("volatility_risk_score")) or 0)
    summary_path = history_dir / f"{today}_technical_summary.json"
    signals_history_path = history_dir / f"{today}_technical_signals.json"
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    signals_history_path.write_text(
        json.dumps({"generated_at": payload.get("generated_at"), "signals": payload.get("signals", []), "composites": payload.get("composites", [])}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        "technical_history_summary_json": str(summary_path),
        "technical_history_signals_json": str(signals_history_path),
    }


def _load_previous_snapshot(history_dir: Path, today: str) -> dict[str, Any]:
    files = sorted(path for path in history_dir.glob("*_technical_signals.json") if not path.name.startswith(today))
    if not files:
        return {}
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _augment_summary_counts(summary: dict[str, Any], composites: list[dict[str, Any]]) -> None:
    summary["strong_clean_confirmation_count"] = sum(1 for item in composites if item.get("technical_confirmation_label") == "Strong Technical Confirmation" and item.get("technical_confirmation_subtype") == "Clean")
    summary["strong_with_risk_count"] = sum(1 for item in composites if item.get("technical_confirmation_label") == "Strong Technical Confirmation" and item.get("technical_confirmation_subtype") == "With Risk")
    summary["positive_clean_confirmation_count"] = sum(1 for item in composites if item.get("technical_confirmation_label") == "Positive Technical Confirmation" and item.get("technical_confirmation_subtype") == "Clean")
    summary["positive_with_risk_count"] = sum(1 for item in composites if item.get("technical_confirmation_label") == "Positive Technical Confirmation" and item.get("technical_confirmation_subtype") == "With Risk")
    summary["technical_conflict_count"] = sum(1 for item in composites if item.get("technical_conflict_count", 0))


def _delta(current: Any, prior: Any) -> float | None:
    current_number = _number(current)
    prior_number = _number(prior)
    if current_number is None or prior_number is None:
        return None
    return round(current_number - prior_number, 2)


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _date_from_generated_at(value: Any) -> str:
    text = str(value or "")
    if len(text) >= 10:
        return text[:10]
    return datetime.now(timezone.utc).date().isoformat()
