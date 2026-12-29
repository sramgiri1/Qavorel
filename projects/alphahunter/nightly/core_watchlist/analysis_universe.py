"""Write the analysis universe consumed by directional, technical, and plan builders."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path

ANALYSIS_UNIVERSE_JSON = "projects/alphahunter/output/nightly/core_watchlist/latest_analysis_universe.json"
TOP_25_JSON = "projects/alphahunter/output/nightly/top_25.json"
LATEST_REPORT_JSON = "projects/alphahunter/output/nightly/latest_report.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_analysis_universe(rows: list[dict[str, Any]], *, path: str | Path | None = None) -> dict[str, Any]:
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        cleaned.append(
            {
                "ticker": ticker,
                "company_name": row.get("company_name") or ticker,
                "sector": row.get("sector") or "Unknown",
                "latest_price": row.get("latest_price"),
                "market_cap": row.get("market_cap"),
                "score": row.get("emerging_rank_score") or row.get("core_watchlist_score") or row.get("score"),
                "core_watchlist_score": row.get("core_watchlist_score"),
                "emerging_rank_score": row.get("emerging_rank_score"),
                "sp500_member": bool(row.get("sp500_member", True)),
                "source_paths": row.get("source_paths") or {},
            }
        )
    payload = {"generated_at": utc_now(), "candidates": cleaned, "top_25": cleaned, "count": len(cleaned)}
    target = resolve_path(path or ANALYSIS_UNIVERSE_JSON)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    top25 = resolve_path(TOP_25_JSON)
    top25.parent.mkdir(parents=True, exist_ok=True)
    top25.write_text(json.dumps(cleaned, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path = resolve_path(LATEST_REPORT_JSON)
    report: dict[str, Any] = {}
    if report_path.exists():
        try:
            loaded = json.loads(report_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                report = loaded
        except json.JSONDecodeError:
            report = {}
    report["generated_at"] = payload["generated_at"]
    report["top_25"] = cleaned
    report["analysis_universe_count"] = len(cleaned)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload
