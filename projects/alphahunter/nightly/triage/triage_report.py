"""Reports and summaries for watchlist triage."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .bucket_rules import BUCKET_DISPLAY_NAMES, BUCKET_ORDER


TRIAGE_DISCLAIMER = "This triage report is for research workflow organization only. It is not investment advice and does not recommend buying, selling, or holding any security."

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"trade\s+now",
    r"\bguaranteed\b",
    r"sure\s+thing",
    r"will\s+outperform",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def build_summary(generated_at: str, triage_name: str, candidates: list[dict[str, Any]], buckets: dict[str, list[dict[str, Any]]], review_queue: list[dict[str, Any]], warnings: list[str], errors: list[str]) -> dict[str, Any]:
    bucket_counts = {bucket: len(items) for bucket, items in buckets.items()}
    return {
        "generated_at": generated_at,
        "triage_name": triage_name,
        "candidate_count": len(candidates),
        "bucket_counts": bucket_counts,
        "review_queue_count": len(review_queue),
        "new_entrant_count": bucket_counts.get("new_entrants", 0),
        "rising_candidate_count": bucket_counts.get("rising_candidates", 0),
        "confirmed_watchlist_count": bucket_counts.get("confirmed_watchlist", 0),
        "catalyst_watch_count": bucket_counts.get("catalyst_watch", 0),
        "high_risk_count": bucket_counts.get("high_risk", 0),
        "weak_outcome_count": bucket_counts.get("weak_outcome_candidates", 0),
        "dropped_count": bucket_counts.get("dropped_from_top_25", 0),
        "data_issue_count": bucket_counts.get("data_issue_candidates", 0),
        "top_review_items": review_queue[:5],
        "warnings": warnings,
        "errors": errors,
    }


def write_triage_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config["output"]
    paths = {
        "latest_triage_report_json": resolve_path(output["latest_triage_report_json"]),
        "latest_triage_report_md": resolve_path(output["latest_triage_report_md"]),
        "latest_triage_summary_json": resolve_path(output["latest_triage_summary_json"]),
        "review_queue": resolve_path(output["review_queue_json"]),
        "watchlist_memory": resolve_path(output["watchlist_memory_json"]),
        "dropped_candidates": resolve_path(output["dropped_candidates_json"]),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(paths["latest_triage_report_json"], payload)
    _write_json(paths["latest_triage_summary_json"], payload["summary"])
    _write_json(paths["review_queue"], payload["review_queue"])
    _write_json(paths["watchlist_memory"], payload["watchlist_memory"])
    _write_json(paths["dropped_candidates"], payload["dropped_candidates"])
    history_dir = resolve_path(output["triage_dir"]) / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    history_path = history_dir / f"{payload['generated_at'][:10]}_triage_snapshot.json"
    _write_json(history_path, payload)
    paths["triage_history_snapshot"] = history_path
    markdown = render_triage_markdown(payload, config)
    if contains_banned_language(markdown):
        raise ValueError("triage report contains blocked language outside the required disclaimer")
    paths["latest_triage_report_md"].write_text(markdown, encoding="utf-8")
    return {key: str(path) for key, path in paths.items()}


def render_triage_markdown(payload: dict[str, Any], config: dict[str, Any]) -> str:
    summary = payload["summary"]
    buckets = payload.get("buckets", {})
    lines = [
        "# AlphaHunter Watchlist Triage Report",
        "",
        "## Triage Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Candidates reviewed: {summary.get('candidate_count', 0)}",
        f"- Review queue items: {summary.get('review_queue_count', 0)}",
        f"- New entrants: {summary.get('new_entrant_count', 0)}",
        f"- Rising candidates: {summary.get('rising_candidate_count', 0)}",
        f"- Confirmed watchlist: {summary.get('confirmed_watchlist_count', 0)}",
        f"- Catalyst watch: {summary.get('catalyst_watch_count', 0)}",
        f"- High risk: {summary.get('high_risk_count', 0)}",
        f"- Weak outcomes: {summary.get('weak_outcome_count', 0)}",
        f"- Data issues: {summary.get('data_issue_count', 0)}",
        "",
        "## Review First",
        "",
        *_review_lines(payload.get("review_queue", [])[:10]),
    ]
    for bucket in BUCKET_ORDER:
        lines.extend(["", f"## {BUCKET_DISPLAY_NAMES[bucket]}", ""])
        lines.extend(_bucket_lines(buckets.get(bucket, []), config))
    lines.extend([
        "",
        "## Watchlist Memory Summary",
        "",
        f"- Memory records: {len(payload.get('watchlist_memory', []))}",
        "",
        "## Outcome Context",
        "",
        "- Outcome context is included where M6 has tracked prior selections.",
        "",
        "## Data Quality Notes",
        "",
        "- Data issue candidates identify missing fields, low quality, stale or conflicting provider data.",
        "",
        "## Disclaimer",
        "",
        TRIAGE_DISCLAIMER,
        "",
    ])
    return "\n".join(lines)


def append_triage_summary_to_report(report_json_path: str | Path, summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path(report_json_path)
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["triage_summary"] = summary
        payload["triage_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = json_path.with_suffix(".md")
    if not markdown_path.exists():
        return
    text = markdown_path.read_text(encoding="utf-8")
    if "## Watchlist Triage" in text:
        return
    section = "\n".join([
        "## Watchlist Triage",
        "",
        f"- Review queue count: {summary.get('review_queue_count', 0)}",
        f"- New entrants: {summary.get('new_entrant_count', 0)}",
        f"- Rising candidates: {summary.get('rising_candidate_count', 0)}",
        f"- Confirmed watchlist: {summary.get('confirmed_watchlist_count', 0)}",
        f"- High-risk candidates: {summary.get('high_risk_count', 0)}",
        f"- Weak outcome candidates: {summary.get('weak_outcome_count', 0)}",
        f"- Dropped candidates: {summary.get('dropped_count', 0)}",
        f"- Data issue candidates: {summary.get('data_issue_count', 0)}",
        f"- Review first: {_review_first(summary.get('top_review_items', []))}",
        f"- Full triage report: {report_path}",
        "",
    ])
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    markdown_path.write_text(text, encoding="utf-8")


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(TRIAGE_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _review_lines(items: list[dict[str, Any]]) -> list[str]:
    if not items:
        return ["- No review queue items generated."]
    return [f"- {item['ticker']}: priority {item['priority_score']}, {item['reason']}" for item in items]


def _bucket_lines(items: list[dict[str, Any]], config: dict[str, Any]) -> list[str]:
    max_items = int(config.get("report", {}).get("max_items_per_bucket", 10))
    if not items:
        return ["- No candidates in this bucket."]
    return [f"- {item['ticker']}: priority {item['priority_score']}, {item['reason']}" for item in items[:max_items]]


def _review_first(items: list[dict[str, Any]]) -> str:
    if not items:
        return "none"
    return ", ".join(item["ticker"] for item in items[:5])
