"""Candidate loading and pool ordering for shared execution fill."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SECTION_MAP: dict[str, dict[str, str]] = {
    "sp500_movers": {"group": "sp500", "source_section": "S&P 500 Mover", "source_pool": "live_quote_computed_mover", "source_type": "live_quote_computed_mover"},
    "sp500_top5": {"group": "sp500", "source_section": "S&P 500 Ready Setup", "source_pool": "fresh_quote_refreshed_setup", "source_type": "live_quote_refreshed_setup"},
    "emerging_leaders": {"group": "emerging", "source_section": "Emerging Ready Entry", "source_pool": "fresh_emerging_ranked", "source_type": "fresh_emerging_ranked"},
    "research_plans": {"group": "market", "source_section": "Market Ready Setup", "source_pool": "repaired_research_plan", "source_type": "repaired_research_plan"},
    "earnings_candidates": {"group": "market", "source_section": "Earnings Calendar Candidate", "source_pool": "fresh_technical_composite", "source_type": "fresh_technical_composite"},
    "directional_signals": {"group": "market", "source_section": "Directional Signal", "source_pool": "fresh_technical_composite", "source_type": "fresh_technical_composite"},
    "technical_confirmation": {"group": "market", "source_section": "Technical Confirmation", "source_pool": "fresh_technical_composite", "source_type": "fresh_technical_composite"},
    "review_queue": {"group": "market", "source_section": "Review Queue", "source_pool": "core_watchlist", "source_type": "core_watchlist"},
    "smart_alerts": {"group": "market", "source_section": "Smart Alert", "source_pool": "core_watchlist", "source_type": "core_watchlist"},
    "high_risk": {"group": "market", "source_section": "High Risk", "source_pool": "latest_artifact_only", "source_type": "latest_artifact_only"},
    "current_email_section": {"group": "market", "source_section": "Previous Email Fallback", "source_pool": "current_email_section", "source_type": "current_email_section"},
}

LIVE_FIRST_POOL_ORDER = [
    "artifact_ready_now_candidates",
    "live_quote_computed_mover",
    "full_sp500_quote_computed_mover_expanded",
    "fresh_quote_refreshed_setup",
    "full_sp500_quote_refreshed_setup_expanded",
    "live_ohlcv_rebuilt_setup",
    "full_sp500_ohlcv_rebuilt_setup_expanded",
    "repaired_research_plan",
    "research_plan_repair_expanded",
    "fresh_technical_composite",
    "technical_composite_expanded",
    "fresh_emerging_ranked",
    "live_market_gainers_json",
    "broad_market_gainers_expanded",
    "emerging_diagnostics_expanded",
    "core_watchlist",
    "core_watchlist_expanded",
    "latest_artifact_only",
    "current_email_section",
]

CACHE_FIRST_POOL_ORDER = [
    "fresh_quote_refreshed_setup",
    "repaired_research_plan",
    "fresh_emerging_ranked",
    "core_watchlist",
    "live_quote_computed_mover",
    "latest_artifact_only",
    "current_email_section",
]

LATEST_ONLY_POOL_ORDER = ["latest_artifact_only", "current_email_section", "fresh_quote_refreshed_setup", "repaired_research_plan", "fresh_emerging_ranked"]


def load_execution_candidates_from_digest(path: str | Path, selected_sections: set[str] | None = None, *, selection_mode: str = "live-first") -> list[dict[str, Any]]:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    rows = candidate_rows_from_digest_payload(payload, selected_sections=selected_sections)
    return order_candidates(rows, selection_mode=selection_mode)


def candidate_rows_from_digest_payload(payload: dict[str, Any], selected_sections: set[str] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    selected = selected_sections or {"sp500", "emerging", "market"}
    for section in payload.get("sections", []):
        if not isinstance(section, dict):
            continue
        section_id = str(section.get("section_id") or "")
        meta = SECTION_MAP.get(section_id)
        if not meta or meta["group"] not in selected:
            continue
        for index, item in enumerate(section.get("items", []), start=1):
            if not isinstance(item, dict):
                continue
            row = dict(item)
            rows.append(
                {
                    "source_section": meta["source_section"],
                    "source_pool": meta["source_pool"],
                    "source_type": meta["source_type"],
                    "source_rank": index,
                    "row": row,
                }
            )
    return rows


def order_candidates(candidates: list[dict[str, Any]], *, selection_mode: str) -> list[dict[str, Any]]:
    order = _pool_order(selection_mode)
    rank = {pool: index for index, pool in enumerate(order)}
    return sorted(
        candidates,
        key=lambda item: (
            rank.get(str(item.get("source_pool") or "unknown"), len(order)),
            int(item.get("source_rank") or 9999),
            str((item.get("row") or {}).get("ticker") or ""),
        ),
    )


def _pool_order(selection_mode: str) -> list[str]:
    if selection_mode == "latest-only":
        return LATEST_ONLY_POOL_ORDER
    if selection_mode == "cache-first":
        return CACHE_FIRST_POOL_ORDER
    return LIVE_FIRST_POOL_ORDER
