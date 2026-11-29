"""Runner integration for data freshness checks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .freshness_checker import check_freshness
from .freshness_config import load_freshness_config
from .freshness_renderer import write_freshness_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_freshness_check(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_freshness_config(config_path)
    payload = check_freshness(config)
    output_paths = write_freshness_outputs(payload, config)
    payload["output_paths"] = output_paths
    _append_to_latest_report(payload.get("summary", {}), output_paths.get("freshness_md", ""))
    return payload


def write_freshness_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_freshness_config(config_path)
    output = config.get("output", {})
    path = resolve_path(output.get("freshness_json", "projects/alphahunter/output/nightly/freshness/latest_freshness.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "status": "failed",
        "errors": [f"{type(error).__name__}: {error}"],
        "summary": {"freshness_status": "unknown", "errors": [str(error)]},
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
        payload["freshness_summary"] = summary
        payload["freshness_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    text = md_path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Data Freshness",
        "",
        f"- Overall freshness: {summary.get('freshness_status', 'unknown')}",
        f"- Price data: {summary.get('price_data_status', 'unknown')}",
        f"- Fundamentals/provider validation: {summary.get('fundamentals_status', 'unknown')}",
        f"- News: {summary.get('news_status', 'unknown')}",
        f"- Stale candidates: {summary.get('stale_candidate_count', 0)}",
        f"- Full freshness report: {report_path}",
        "",
    ])
    if "## Data Freshness" in text:
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")
