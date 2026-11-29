"""Bucket file writers for triage output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .bucket_rules import BUCKET_DISPLAY_NAMES


MARKDOWN_BUCKETS = {"new_entrants", "rising_candidates", "confirmed_watchlist", "catalyst_watch", "high_risk", "dropped_from_top_25"}


def write_bucket_outputs(bucket_dir_value: str | Path, buckets: dict[str, list[dict[str, Any]]]) -> dict[str, str]:
    bucket_dir = resolve_path(bucket_dir_value)
    bucket_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for bucket, items in buckets.items():
        json_path = bucket_dir / f"{bucket}.json"
        json_path.write_text(json.dumps(items, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths[f"bucket_{bucket}"] = str(json_path)
        if bucket in MARKDOWN_BUCKETS:
            md_path = bucket_dir / f"{bucket}.md"
            md_path.write_text(_render_bucket(bucket, items), encoding="utf-8")
            paths[f"bucket_{bucket}_markdown"] = str(md_path)
    return paths


def _render_bucket(bucket: str, items: list[dict[str, Any]]) -> str:
    lines = [f"# {BUCKET_DISPLAY_NAMES.get(bucket, bucket)}", ""]
    if not items:
        lines.append("- No candidates in this bucket.")
    for item in items:
        lines.append(f"- {item['ticker']}: priority {item['priority_score']}, {item['reason']}")
    return "\n".join(lines) + "\n"
