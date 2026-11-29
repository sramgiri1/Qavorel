"""Render and persist Smart Alert reports."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import resolve_path


ALERT_DISCLAIMER = "This alert report is for research workflow prioritization only. It is not investment advice and does not recommend buying, selling, or holding any security."

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"trade\s+now",
    r"enter\s+position",
    r"exit\s+position",
    r"\bguaranteed\b",
    r"sure\s+thing",
    r"will\s+outperform",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def build_summary(generated_at: str, alert_name: str, alerts: list[dict[str, Any]], suppressed_alerts: list[dict[str, Any]], warnings: list[str], errors: list[str], max_top: int = 10) -> dict[str, Any]:
    all_alerts = alerts + suppressed_alerts
    counts_by_type: dict[str, int] = {}
    for alert in alerts:
        counts_by_type[alert["alert_type"]] = counts_by_type.get(alert["alert_type"], 0) + 1
    return {
        "generated_at": generated_at,
        "alert_name": alert_name,
        "total_alerts": len(all_alerts),
        "unsuppressed_alerts": len(alerts),
        "suppressed_alerts": len(suppressed_alerts),
        "critical_count": sum(1 for alert in alerts if alert.get("severity") == "critical"),
        "important_count": sum(1 for alert in alerts if alert.get("severity") == "important"),
        "watch_count": sum(1 for alert in alerts if alert.get("severity") == "watch"),
        "info_count": sum(1 for alert in alerts if alert.get("severity") == "info"),
        "alert_counts_by_type": counts_by_type,
        "top_alerts": alerts[:max_top],
        "warnings": warnings,
        "errors": errors,
    }


def write_alert_outputs(payload: dict[str, Any], config: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, str]:
    output = config["output"]
    paths = {
        "latest_alerts_json": resolve_path(output["latest_alerts_json"]),
        "latest_alerts_md": resolve_path(output["latest_alerts_md"]),
        "latest_alert_summary_json": resolve_path(output["latest_alert_summary_json"]),
        "alert_history_json": resolve_path(output["alert_history_json"]),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(paths["latest_alerts_json"], payload)
    _write_json(paths["latest_alert_summary_json"], payload["summary"])
    _write_json(paths["alert_history_json"], history)
    history_dir = resolve_path(output["alert_dir"]) / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    history_path = history_dir / f"{payload['generated_at'][:10]}_alerts.json"
    _write_json(history_path, payload)
    paths["alert_history_snapshot"] = history_path
    markdown = render_alert_markdown(payload, history, config)
    if contains_banned_language(markdown):
        raise ValueError("alert report contains blocked language outside the required disclaimer")
    paths["latest_alerts_md"].write_text(markdown, encoding="utf-8")
    return {key: str(path) for key, path in paths.items()}


def render_alert_markdown(payload: dict[str, Any], history: list[dict[str, Any]], config: dict[str, Any]) -> str:
    summary = payload["summary"]
    alerts = payload.get("alerts", [])
    suppressed = payload.get("suppressed_alerts", [])
    lines = [
        "# AlphaHunter Smart Alerts",
        "",
        "## Smart Alerts Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Unsuppressed alerts: {summary.get('unsuppressed_alerts', 0)}",
        f"- Suppressed alerts: {summary.get('suppressed_alerts', 0)}",
        f"- Critical: {summary.get('critical_count', 0)}",
        f"- Important: {summary.get('important_count', 0)}",
        f"- Watch: {summary.get('watch_count', 0)}",
        "",
        "## Critical Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("severity") == "critical"]),
        "",
        "## Important Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("severity") == "important"]),
        "",
        "## Watch Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("severity") == "watch"]),
        "",
        "## Top Review Alerts",
        "",
        *_alert_lines(alerts[: int(config.get("report", {}).get("max_alerts_email", 10))]),
        "",
        "## New High-Score Entrants",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") in {"high_score_new_entrant", "strong_new_entrant"}]),
        "",
        "## Score Surge Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") in {"score_surge", "rank_surge"}]),
        "",
        "## Breakout and Volume Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") in {"breakout_confirmed", "volume_surge"}]),
        "",
        "## Upcoming Earnings Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") == "upcoming_earnings_soon"]),
        "",
        "## Risk and Data Quality Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") in {"risk_worsened", "data_quality_issue"}]),
        "",
        "## Catalyst Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") in {"positive_catalyst_detected", "risk_catalyst_detected", "catalyst_plus_volume", "catalyst_plus_breakout", "manual_news_review_required"}]),
        "",
        "## Weak Outcome Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") == "weak_outcome_detected"]),
        "",
        "## Dropped Candidate Alerts",
        "",
        *_alert_lines([alert for alert in alerts if alert.get("alert_type") == "dropped_sharply"]),
        "",
        "## Suppressed / Deduplicated Alerts",
        "",
        *_suppressed_lines(suppressed),
        "",
        "## Alert History Summary",
        "",
        f"- History records: {len(history)}",
        "",
        "## Disclaimer",
        "",
        ALERT_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def append_alert_summary_to_report(report_json_path: str | Path, summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path(report_json_path)
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["alert_summary"] = summary
        payload["alert_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = json_path.with_suffix(".md")
    if not markdown_path.exists():
        return
    text = markdown_path.read_text(encoding="utf-8")
    if "## Smart Alerts" in text:
        return
    section = "\n".join([
        "## Smart Alerts",
        "",
        f"- Total alerts: {summary.get('total_alerts', 0)}",
        f"- Critical alerts: {summary.get('critical_count', 0)}",
        f"- Important alerts: {summary.get('important_count', 0)}",
        f"- Watch alerts: {summary.get('watch_count', 0)}",
        f"- Suppressed alerts: {summary.get('suppressed_alerts', 0)}",
        f"- Top alerts: {_top_alerts(summary.get('top_alerts', []))}",
        f"- Full alert report: {report_path}",
        "",
    ])
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    markdown_path.write_text(text, encoding="utf-8")


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(ALERT_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _alert_lines(alerts: list[dict[str, Any]]) -> list[str]:
    if not alerts:
        return ["- No alerts in this section."]
    return [f"- {alert['ticker']}: {alert['severity']} priority {alert['priority_score']}, {alert['reason']}" for alert in alerts[:10]]


def _suppressed_lines(alerts: list[dict[str, Any]]) -> list[str]:
    if not alerts:
        return ["- No alerts suppressed by cooldowns."]
    return [f"- {alert['ticker']} {alert['alert_type']}: {alert.get('suppression_reason')}" for alert in alerts[:10]]


def _top_alerts(alerts: list[dict[str, Any]]) -> str:
    if not alerts:
        return "none"
    return ", ".join(f"{alert.get('ticker')}:{alert.get('alert_type')}" for alert in alerts[:5])
