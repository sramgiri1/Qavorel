"""Render freshness reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

from ..config import resolve_path


DISCLAIMER = "This data freshness report is for local research workflow monitoring only. It is not investment advice and does not recommend buying, selling, or holding any security."


def write_freshness_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    json_path = resolve_path(output.get("freshness_json", "projects/alphahunter/output/nightly/freshness/latest_freshness.json"))
    md_path = resolve_path(output.get("freshness_md", "projects/alphahunter/output/nightly/freshness/latest_freshness.md"))
    summary_path = resolve_path(output.get("freshness_summary_json", "projects/alphahunter/output/nightly/freshness/latest_freshness_summary.json"))
    for path in [json_path, md_path, summary_path]:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    payload["output_paths"] = {
        "freshness_json": str(json_path),
        "freshness_md": str(md_path),
        "freshness_summary_json": str(summary_path),
    }
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    payload["summary"]["output_paths"] = payload["output_paths"]
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_freshness_markdown(payload), encoding="utf-8")
    return payload["output_paths"]


def render_freshness_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    lines = [
        f"# {PRODUCT_BRAND} Data Freshness",
        "",
        "## Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Overall freshness: {summary.get('freshness_status')}",
        f"- Critical data: {summary.get('critical_data_status')}",
        f"- Price data: {summary.get('price_data_status')} ({summary.get('stale_price_count', 0)} stale candidate(s))",
        f"- Fundamentals/provider validation: {summary.get('fundamentals_status')} ({summary.get('stale_fundamentals_count', 0)} stale candidate(s))",
        f"- Optional news/catalyst data: {summary.get('optional_data_status')} ({summary.get('news_unknown_candidate_count', 0)} unknown candidate(s), {summary.get('stale_news_count', 0)} stale candidate(s))",
        f"- FMP mode: {summary.get('fmp_mode')}",
        f"- Critical stale candidates: {summary.get('critical_stale_candidate_count', 0)}",
        f"- Optional data unknown candidates: {summary.get('optional_unknown_candidate_count', 0)}",
        "",
        "## Run-Level Files",
        "",
        "| File | Status | Age Hours | Path |",
        "| --- | --- | ---: | --- |",
    ]
    for item in payload.get("run_level", []):
        lines.append(f"| {item.get('label')} | {item.get('status')} | {item.get('age_hours') if item.get('age_hours') is not None else 'n/a'} | {item.get('path')} |")
    lines.extend(["", "## Candidate Freshness Flags", ""])
    candidates = [item for item in payload.get("candidate_freshness", []) if item.get("stale_flags")]
    if not candidates:
        lines.append("- No candidate-level stale flags were detected.")
    else:
        for item in candidates[:50]:
            lines.append(f"- {item.get('ticker')}: {', '.join(item.get('stale_flags', []))}")
    unknown_candidates = [item for item in payload.get("candidate_freshness", []) if item.get("optional_unknown_flags")]
    if unknown_candidates:
        lines.extend(["", "## Optional Unknown Data", ""])
        for item in unknown_candidates[:50]:
            lines.append(f"- {item.get('ticker')}: {', '.join(item.get('optional_unknown_flags', []))}")
    if payload.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in payload.get("warnings", []))
    lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
    return brand_text("\n".join(lines))
