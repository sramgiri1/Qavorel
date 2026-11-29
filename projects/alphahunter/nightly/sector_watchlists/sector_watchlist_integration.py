"""Runner integration for sector watchlists."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .sector_watchlist_builder import build_sector_watchlists
from .sector_watchlist_config import load_sector_watchlist_config
from .sector_watchlist_renderer import write_sector_watchlist_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_sector_watchlists(config_path: str | Path | None = None) -> dict[str, Any]:
    config = load_sector_watchlist_config(config_path)
    payload = build_sector_watchlists(config)
    output_paths = write_sector_watchlist_outputs(payload, config)
    payload["output_paths"] = output_paths
    _append_to_latest_report(payload.get("summary", {}), output_paths.get("sector_watchlists_md", ""))
    return payload


def write_sector_watchlist_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_sector_watchlist_config(config_path)
    output = config.get("output", {})
    path = resolve_path(output.get("sector_watchlists_json", "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": utc_now(),
        "enabled": True,
        "status": "failed",
        "errors": [f"{type(error).__name__}: {error}"],
        "summary": {"candidate_count": 0, "sector_count": 0, "errors": [str(error)]},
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
        payload["sector_watchlist_summary"] = summary
        payload["sector_watchlist_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path = json_path.with_suffix(".md")
    if not md_path.exists():
        return
    text = md_path.read_text(encoding="utf-8")
    section = "\n".join([
        "## Sector & Catalyst Watchlists",
        "",
        f"- Active sector groups: {summary.get('sector_count', 0)}",
        f"- Candidates grouped: {summary.get('candidate_count', 0)}",
        f"- Catalyst links: {summary.get('catalyst_count', 0)}",
        f"- Stale-data candidates: {summary.get('stale_data_count', 0)}",
        f"- Full sector watchlist report: {report_path}",
        "",
    ])
    if "## Sector & Catalyst Watchlists" in text:
        return
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    md_path.write_text(text, encoding="utf-8")
