"""Render sector watchlist outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


DISCLAIMER = "This sector watchlist report is for research workflow prioritization only. It is not investment advice and does not recommend buying, selling, or holding any security."


def write_sector_watchlist_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    json_path = resolve_path(output.get("sector_watchlists_json", "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.json"))
    md_path = resolve_path(output.get("sector_watchlists_md", "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlists.md"))
    summary_path = resolve_path(output.get("sector_watchlist_summary_json", "projects/alphahunter/output/nightly/sector_watchlists/latest_sector_watchlist_summary.json"))
    for path in [json_path, md_path, summary_path]:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    payload["output_paths"] = {
        "sector_watchlists_json": str(json_path),
        "sector_watchlists_md": str(md_path),
        "sector_watchlist_summary_json": str(summary_path),
    }
    payload["summary"]["output_paths"] = payload["output_paths"]
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_sector_watchlist_markdown(payload), encoding="utf-8")
    return payload["output_paths"]


def render_sector_watchlist_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# AlphaHunter Sector & Catalyst Watchlists",
        "",
        "## Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Candidate count: {payload.get('summary', {}).get('candidate_count', 0)}",
        f"- Sectors with candidates: {payload.get('summary', {}).get('sector_count', 0)}",
        f"- Catalyst links: {payload.get('summary', {}).get('catalyst_count', 0)}",
        f"- Stale data flags: {payload.get('summary', {}).get('stale_data_count', 0)}",
        f"- Local-only mode: {payload.get('local_only_mode')}",
        "",
    ]
    for sector in payload.get("sectors", []):
        if not sector.get("candidate_count"):
            continue
        lines.extend([
            f"## {sector.get('sector_group')}",
            "",
            f"- Candidates: {sector.get('candidate_count', 0)}",
            f"- Catalyst links: {sector.get('catalyst_count', 0)}",
            f"- Risk-flagged candidates: {sector.get('risk_count', 0)}",
            f"- Stale-data candidates: {sector.get('stale_data_count', 0)}",
            f"- Top candidate: {sector.get('top_candidate') or 'n/a'}",
            "",
            "| Ticker | Signal | Score | Catalysts | Risk Flags | Stale Flags | Reason |",
            "| --- | --- | ---: | ---: | --- | --- | --- |",
        ])
        for item in sector.get("items", [])[:10]:
            lines.append(
                f"| {item.get('ticker')} | {item.get('directional_signal')} | {_number(item.get('score'))} | "
                f"{item.get('catalyst_count', 0)} | {_join(item.get('risk_flags'))} | {_join(item.get('stale_flags'))} | {item.get('reason') or ''} |"
            )
        lines.append("")
    if payload.get("warnings"):
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {warning}" for warning in payload.get("warnings", []))
        lines.append("")
    lines.extend(["## Disclaimer", "", DISCLAIMER, ""])
    return "\n".join(lines)


def _number(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value:.1f}"


def _join(values: Any) -> str:
    if not isinstance(values, list) or not values:
        return "none"
    return ", ".join(str(value) for value in values[:4])

