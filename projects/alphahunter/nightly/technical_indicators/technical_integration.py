"""Runner integration for M18 technical indicators."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .indicator_builder import build_technical_indicators
from .technical_config import load_technical_config
from .technical_report import write_technical_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_technical_indicators(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_technical_config(config_path)
    payload = build_technical_indicators(config)
    output_paths = write_technical_outputs(payload, config)
    payload["output_paths"] = output_paths
    _append_to_latest_report(payload.get("summary", {}), output_paths.get("technical_report_md", ""))
    return payload


def write_technical_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_technical_config(config_path)
    output = config.get("output", {})
    path = resolve_path(output.get("technical_summary_json", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_summary.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "mode": config.get("mode", "shadow"),
        "ta_available": False,
        "provider_calls_made": 0,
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
        payload["technical_indicator_summary"] = summary
        payload["technical_indicator_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    text = md_path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Technical Confirmation",
        "",
        f"- Mode: {summary.get('mode', 'shadow')}",
        f"- Strong technical confirmations: {summary.get('strong_technical_confirmation_count', 0)}",
        f"- Positive technical confirmations: {summary.get('positive_technical_confirmation_count', 0)}",
        f"- Mixed technical setups: {summary.get('mixed_technical_setup_count', 0)}",
        f"- Overextended risk candidates: {summary.get('overextended_risk_count', 0)}",
        f"- Insufficient technical data: {summary.get('insufficient_history_count', 0)}",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- Full technical report: {report_path}",
        "",
    ])
    if "## Technical Confirmation" in text:
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")

