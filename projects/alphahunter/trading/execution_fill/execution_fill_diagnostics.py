"""Writers for execution fill diagnostics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import brand_metadata

from .execution_fill_renderer import render_evidence_html, render_execution_fill_html, render_quality_html, render_rejections_html
from .execution_fill_types import ExecutionFillResult
from .execution_fill_quality import quality_payload

OUT = Path("projects/alphahunter/output/trading/execution_fill")


def write_execution_fill_outputs(result: ExecutionFillResult) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {**brand_metadata(), **result.to_dict()}
    safe = redact(payload)
    fill_json = OUT / "latest_execution_fill.json"
    fill_html = OUT / "latest_execution_fill.html"
    rejections_json = OUT / "latest_execution_rejections.json"
    rejections_html = OUT / "latest_execution_rejections.html"
    evidence_json = OUT / "latest_execution_evidence.json"
    evidence_html = OUT / "latest_execution_evidence.html"
    summary_json = OUT / "latest_execution_fill_summary.json"
    summary_html = OUT / "latest_execution_fill_summary.html"
    quality_json = OUT / "latest_execution_fill_quality.json"
    quality_html = OUT / "latest_execution_fill_quality.html"
    rejections_payload = {
        **brand_metadata(),
        "rejections": safe.get("rejections", []),
        "terminal_status": safe.get("terminal_status"),
        "search_terminal_status": safe.get("search_terminal_status"),
        "placement_release_status": safe.get("placement_release_status"),
    }
    evidence_payload = {
        **brand_metadata(),
        "evidence": safe.get("evidence", []),
        "terminal_status": safe.get("terminal_status"),
        "search_terminal_status": safe.get("search_terminal_status"),
        "placement_release_status": safe.get("placement_release_status"),
    }
    summary_payload: dict[str, Any] = {
        **brand_metadata(),
        "terminal_status": safe.get("terminal_status"),
        "search_terminal_status": safe.get("search_terminal_status"),
        "placement_release_status": safe.get("placement_release_status"),
        "execution_requested_count": safe.get("execution_requested_count"),
        "execution_built_count": safe.get("execution_built_count"),
        "execution_ticket_count": safe.get("execution_ticket_count"),
        "candidates_attempted": safe.get("candidates_attempted"),
        "candidate_seeds_loaded": safe.get("candidate_seeds_loaded"),
        "validation_attempts": safe.get("validation_attempts"),
        "duplicate_seed_skips": safe.get("duplicate_seed_skips"),
        "candidate_producers": safe.get("candidate_producers", []),
        "top_rejection_reasons": _top_rejection_reasons(safe.get("rejections", [])),
        "warnings": safe.get("warnings", []),
        "errors": safe.get("errors", []),
    }
    quality = quality_payload(safe)
    fill_json.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fill_html.write_text(render_execution_fill_html(safe), encoding="utf-8")
    rejections_json.write_text(json.dumps(redact(rejections_payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rejections_html.write_text(render_rejections_html(redact(rejections_payload)), encoding="utf-8")
    evidence_json.write_text(json.dumps(redact(evidence_payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evidence_html.write_text(render_evidence_html(redact(evidence_payload)), encoding="utf-8")
    summary_json.write_text(json.dumps(redact(summary_payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_html.write_text(render_execution_fill_html(redact(summary_payload)), encoding="utf-8")
    quality_json.write_text(json.dumps(redact(quality), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality_html.write_text(render_quality_html(redact(quality)), encoding="utf-8")
    return {
        "execution_fill_json": str(fill_json),
        "execution_fill_html": str(fill_html),
        "execution_rejections_json": str(rejections_json),
        "execution_rejections_html": str(rejections_html),
        "execution_evidence_json": str(evidence_json),
        "execution_evidence_html": str(evidence_html),
        "execution_fill_summary_json": str(summary_json),
        "execution_fill_summary_html": str(summary_html),
        "execution_fill_quality_json": str(quality_json),
        "execution_fill_quality_html": str(quality_html),
    }


def _top_rejection_reasons(rejections: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in rejections:
        reason = str(item.get("reason") or "unknown")
        for part in [chunk.strip() for chunk in reason.split(";") if chunk.strip()]:
            counts[part] = counts.get(part, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: item[1], reverse=True)[:10])
