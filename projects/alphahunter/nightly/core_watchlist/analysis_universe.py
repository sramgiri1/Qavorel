"""Write the analysis universe consumed by directional, technical, and plan builders."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path

ANALYSIS_UNIVERSE_JSON = "projects/alphahunter/output/nightly/core_watchlist/latest_analysis_universe.json"
CORE_WATCHLIST_JSON = "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json"
DEFAULT_ANALYSIS_CAP = 150


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def ensure_analysis_inputs(config: dict[str, Any]) -> dict[str, Any]:
    inputs = config.setdefault("input_files", {})
    production_like = any("projects/alphahunter/output/nightly" in str(value) for value in inputs.values())
    if production_like or not inputs:
        inputs.setdefault("analysis_universe_json", ANALYSIS_UNIVERSE_JSON)
        inputs.setdefault("core_watchlist_json", CORE_WATCHLIST_JSON)
    return config


def write_analysis_universe(
    rows: list[dict[str, Any]],
    *,
    path: str | Path | None = None,
    cap: int = DEFAULT_ANALYSIS_CAP,
    watchlist_controls: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    from projects.alphahunter.nightly.ranking import score_rank_key

    ranked = sorted(
        rows,
        key=lambda row: score_rank_key(row.get("emerging_rank_score") or row.get("core_watchlist_score") or row.get("score"), row.get("ticker")),
    )
    core_first = [row for row in ranked if row.get("sp500_member", True) and row.get("selected", True)]
    non_sp500 = [row for row in ranked if not row.get("sp500_member", True)]
    reserved_non_sp500 = min(len(non_sp500), max(40, int(cap) // 3))
    core_slots = max(0, int(cap) - reserved_non_sp500)
    reserved_tickers = {str(row.get("ticker") or "").upper() for row in core_first[:core_slots] + non_sp500[:reserved_non_sp500]}
    remainder = [row for row in ranked if str(row.get("ticker") or "").upper() not in reserved_tickers]
    ordered = core_first[:core_slots] + non_sp500[:reserved_non_sp500] + remainder
    for row in ordered:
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
        if len(cleaned) >= max(1, int(cap)):
            break
    payload = {
        "generated_at": utc_now(),
        "candidates": cleaned,
        "count": len(cleaned),
        "cap": int(cap),
        "watchlist_controls": watchlist_controls or {},
    }
    target = resolve_path(path or ANALYSIS_UNIVERSE_JSON)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload
