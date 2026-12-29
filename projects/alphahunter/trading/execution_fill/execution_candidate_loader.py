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
    "fresh_quote_refreshed_setup",
    "full_sp500_quote_refreshed_setup_expanded",
    "fresh_emerging_ranked",
    "live_ohlcv_rebuilt_setup",
    "full_sp500_ohlcv_rebuilt_setup_expanded",
    "repaired_research_plan",
    "research_plan_repair_expanded",
    "fresh_technical_composite",
    "technical_composite_expanded",
    "live_quote_computed_mover",
    "full_sp500_quote_computed_mover_expanded",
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
    "fresh_emerging_ranked",
    "repaired_research_plan",
    "live_quote_computed_mover",
    "core_watchlist",
    "latest_artifact_only",
    "current_email_section",
]

POOL_SECTION_GROUP = {
    "artifact_ready_now_candidates": None,
    "fresh_quote_refreshed_setup": "sp500",
    "full_sp500_quote_refreshed_setup_expanded": "sp500",
    "live_quote_computed_mover": "sp500",
    "full_sp500_quote_computed_mover_expanded": "sp500",
    "live_ohlcv_rebuilt_setup": "sp500",
    "full_sp500_ohlcv_rebuilt_setup_expanded": "sp500",
    "fresh_emerging_ranked": "emerging",
    "emerging_diagnostics_expanded": "emerging",
    "repaired_research_plan": "market",
    "research_plan_repair_expanded": "market",
    "fresh_technical_composite": "market",
    "technical_composite_expanded": "market",
    "live_market_gainers_json": "market",
    "broad_market_gainers_expanded": "market",
    "core_watchlist": "sp500",
    "core_watchlist_expanded": "sp500",
    "latest_artifact_only": None,
    "current_email_section": None,
}

UNSCORED_FALLBACK_POOLS = {
    "core_watchlist",
    "core_watchlist_expanded",
    "latest_artifact_only",
    "current_email_section",
    "emerging_diagnostics_expanded",
    "full_sp500_quote_computed_mover_expanded",
    "broad_market_gainers_expanded",
    "live_market_gainers_json",
    "technical_composite_expanded",
    "research_plan_repair_expanded",
    "full_sp500_ohlcv_rebuilt_setup_expanded",
}

LATEST_ONLY_POOL_ORDER = ["latest_artifact_only", "current_email_section", "fresh_quote_refreshed_setup", "repaired_research_plan", "fresh_emerging_ranked"]


def load_execution_candidates_from_digest(path: str | Path, selected_sections: set[str] | None = None, *, selection_mode: str = "live-first") -> list[dict[str, Any]]:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    rows = candidate_rows_from_digest_payload(payload, selected_sections=selected_sections)
    return order_candidates(rows, selection_mode=selection_mode)


def normalize_section_groups(selected_sections: set[str] | list[str] | str | None) -> set[str]:
    if selected_sections is None:
        return {"sp500", "emerging", "market"}
    if isinstance(selected_sections, str):
        values = [item.strip().lower() for item in selected_sections.split(",")]
    else:
        values = [str(item).strip().lower() for item in selected_sections]
    groups = {item for item in values if item}
    return groups or {"sp500", "emerging", "market"}


def pool_allowed_for_sections(
    source_pool: str,
    selected_sections: set[str] | None,
    *,
    allow_unscored_fallback_pools: bool = False,
) -> bool:
    pool = str(source_pool or "")
    if pool in UNSCORED_FALLBACK_POOLS and not allow_unscored_fallback_pools:
        return False
    group = POOL_SECTION_GROUP.get(pool)
    if group is None:
        return True
    selected = normalize_section_groups(selected_sections)
    return group in selected


def filter_candidates_for_sections(
    candidates: list[dict[str, Any]],
    selected_sections: set[str] | None,
    *,
    allow_unscored_fallback_pools: bool = False,
) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for candidate in candidates:
        pool = str(candidate.get("source_pool") or "")
        section = str(candidate.get("source_section") or "")
        group = POOL_SECTION_GROUP.get(pool)
        if group is None:
            section_l = section.lower()
            if "emerging" in section_l:
                group = "emerging"
            elif "s&p" in section_l or "sp500" in section_l or "mover" in section_l:
                group = "sp500"
            elif section:
                group = "market"
        if pool in UNSCORED_FALLBACK_POOLS and not allow_unscored_fallback_pools:
            continue
        if group and group not in normalize_section_groups(selected_sections):
            continue
        kept.append(candidate)
    return kept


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
