"""Mode-aware candidate pool ordering and source annotation."""

from __future__ import annotations

from typing import Any

from .selection_source_types import SelectionSourceType


LIVE_FIRST_POOL_ORDER: dict[str, list[str]] = {
    "sp500_movers": [
        "live_gainers",
        "live_market_gainers",
        "etrade_quote_computed",
        "yfinance_quote_computed",
        "latest_sp500_movers",
        "local_cache_computed_selected",
        "local_cache_computed_records",
        "latest_sp500_ranked_candidates",
        "current_email_section",
    ],
    "sp500_setups": [
        "live_sp500_gainer_seeds",
        "etrade_quote_computed_sp500_gainers",
        "fresh_quote_refreshed_setup",
        "live_ohlcv_rebuilt_setup",
        "latest_sp500_ranked_candidates",
        "research_plan_candidates",
        "technical_composites",
        "technical_signals",
        "core_watchlist_selected",
        "core_watchlist_records",
        "latest_completed_sp500_setups",
        "current_email_section",
    ],
    "emerging_leaders": [
        "live_market_gainers_json",
        "live_sp500_gainers_json",
        "etrade_computed_market_gainers",
        "etrade_computed_sp500_gainers",
        "emerging_ranked_candidates",
        "emerging_emerging_leaders",
        "emerging_diagnostics",
        "emerging_diagnostics_candidates",
        "research_plan_theme_candidates",
        "core_watchlist_selected",
        "core_watchlist_records",
        "current_email_section",
    ],
}


CACHE_FIRST_POOL_ORDER: dict[str, list[str]] = {
    "sp500_movers": [
        "current_email_section",
        "latest_sp500_movers",
        "local_cache_computed_selected",
        "local_cache_computed_records",
        "live_gainers",
        "live_market_gainers",
        "etrade_quote_computed",
        "yfinance_quote_computed",
    ],
    "sp500_setups": [
        "current_email_section",
        "latest_sp500_ranked_candidates",
        "latest_completed_sp500_setups",
        "research_plan_candidates",
        "core_watchlist_selected",
        "core_watchlist_records",
        "technical_composites",
        "technical_signals",
        "live_sp500_gainer_seeds",
        "etrade_quote_computed_sp500_gainers",
    ],
    "emerging_leaders": [
        "current_email_section",
        "emerging_ranked_candidates",
        "emerging_emerging_leaders",
        "emerging_diagnostics",
        "emerging_diagnostics_candidates",
        "core_watchlist_selected",
        "core_watchlist_records",
        "research_plan_theme_candidates",
        "live_market_gainers_json",
        "live_sp500_gainers_json",
        "etrade_computed_market_gainers",
        "etrade_computed_sp500_gainers",
    ],
}


LATEST_ONLY_POOL_ORDER: dict[str, list[str]] = {
    "sp500_movers": ["current_email_section", "latest_sp500_movers", "local_cache_computed_selected", "local_cache_computed_records"],
    "sp500_setups": ["current_email_section", "latest_sp500_ranked_candidates", "latest_completed_sp500_setups", "research_plan_candidates", "core_watchlist_selected", "core_watchlist_records"],
    "emerging_leaders": ["current_email_section", "emerging_ranked_candidates", "emerging_emerging_leaders", "emerging_diagnostics", "emerging_diagnostics_candidates", "research_plan_theme_candidates", "core_watchlist_selected", "core_watchlist_records"],
}


SOURCE_TYPE_BY_POOL = {
    "live_gainers": SelectionSourceType.LIVE_GAINER.value,
    "live_market_gainers": SelectionSourceType.LIVE_MARKET_GAINER.value,
    "live_sp500_gainer_seeds": SelectionSourceType.LIVE_GAINER.value,
    "live_market_gainers_json": SelectionSourceType.LIVE_MARKET_GAINER.value,
    "live_sp500_gainers_json": SelectionSourceType.LIVE_GAINER.value,
    "etrade_quote_computed": SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value,
    "yfinance_quote_computed": SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value,
    "etrade_quote_computed_sp500_gainers": SelectionSourceType.LIVE_QUOTE_REFRESHED_SETUP.value,
    "etrade_computed_market_gainers": SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value,
    "etrade_computed_sp500_gainers": SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value,
    "fresh_quote_refreshed_setup": SelectionSourceType.LIVE_QUOTE_REFRESHED_SETUP.value,
    "live_ohlcv_rebuilt_setup": SelectionSourceType.LIVE_OHLCV_REBUILT_SETUP.value,
    "technical_composites": SelectionSourceType.FRESH_TECHNICAL_COMPOSITE.value,
    "technical_signals": SelectionSourceType.FRESH_TECHNICAL_COMPOSITE.value,
    "emerging_ranked_candidates": SelectionSourceType.FRESH_EMERGING_RANKED.value,
    "emerging_emerging_leaders": SelectionSourceType.FRESH_EMERGING_RANKED.value,
    "emerging_diagnostics": SelectionSourceType.FRESH_EMERGING_DIAGNOSTICS.value,
    "emerging_diagnostics_candidates": SelectionSourceType.FRESH_EMERGING_DIAGNOSTICS.value,
    "research_plan_candidates": SelectionSourceType.RESEARCH_PLAN_CANDIDATE.value,
    "research_plan_theme_candidates": SelectionSourceType.RESEARCH_PLAN_CANDIDATE.value,
    "core_watchlist_selected": SelectionSourceType.CORE_WATCHLIST.value,
    "core_watchlist_records": SelectionSourceType.CORE_WATCHLIST.value,
    "latest_sp500_ranked_candidates": SelectionSourceType.LATEST_RANKED_CANDIDATE.value,
    "latest_completed_sp500_setups": SelectionSourceType.LATEST_ARTIFACT_ONLY.value,
    "latest_sp500_movers": SelectionSourceType.LATEST_ARTIFACT_ONLY.value,
    "local_cache_computed_selected": SelectionSourceType.LOCAL_CACHE_COMPUTED.value,
    "local_cache_computed_records": SelectionSourceType.LOCAL_CACHE_COMPUTED.value,
    "current_email_section": SelectionSourceType.CURRENT_EMAIL_SECTION.value,
    "previous_email_fallback": SelectionSourceType.PREVIOUS_EMAIL_FALLBACK.value,
}


LIVE_SOURCE_TYPES = {
    SelectionSourceType.LIVE_GAINER.value,
    SelectionSourceType.LIVE_MARKET_GAINER.value,
    SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value,
    SelectionSourceType.LIVE_QUOTE_REFRESHED_SETUP.value,
    SelectionSourceType.LIVE_OHLCV_REBUILT_SETUP.value,
    SelectionSourceType.FRESH_TECHNICAL_COMPOSITE.value,
    SelectionSourceType.FRESH_EMERGING_RANKED.value,
    SelectionSourceType.FRESH_EMERGING_DIAGNOSTICS.value,
}


CACHE_SOURCE_TYPES = {
    SelectionSourceType.CORE_WATCHLIST.value,
    SelectionSourceType.LOCAL_CACHE_COMPUTED.value,
    SelectionSourceType.RESEARCH_PLAN_CANDIDATE.value,
    SelectionSourceType.LATEST_RANKED_CANDIDATE.value,
    SelectionSourceType.LATEST_ARTIFACT_ONLY.value,
    SelectionSourceType.STALE_CACHE.value,
    SelectionSourceType.CURRENT_EMAIL_SECTION.value,
    SelectionSourceType.PREVIOUS_EMAIL_FALLBACK.value,
}


def pool_order(section: str, selection_mode: str) -> list[str]:
    if selection_mode == "live-first":
        return LIVE_FIRST_POOL_ORDER.get(section, [])
    if selection_mode == "latest-only":
        return LATEST_ONLY_POOL_ORDER.get(section, [])
    return CACHE_FIRST_POOL_ORDER.get(section, [])


def order_pool(pool: list[dict[str, Any]], *, section: str, selection_mode: str) -> list[dict[str, Any]]:
    order = pool_order(section, selection_mode)
    priority = {name: index for index, name in enumerate(order)}
    output: list[dict[str, Any]] = []
    for index, item in enumerate(pool, start=1):
        row = dict(item)
        available = _available_pools(row)
        best_pool = _best_pool(available, priority, row)
        source_type = source_type_for_pool(best_pool)
        row["available_source_pools"] = available
        row["selected_source_pool"] = best_pool
        row["selected_source_type"] = source_type
        row["selection_sort_priority"] = priority.get(best_pool, 10_000)
        row["selection_source_rank"] = index
        row["live_market_data_used"] = source_type in LIVE_SOURCE_TYPES
        row["selected_from_cache"] = source_type in CACHE_SOURCE_TYPES and source_type not in {
            SelectionSourceType.CURRENT_EMAIL_SECTION.value,
            SelectionSourceType.PREVIOUS_EMAIL_FALLBACK.value,
        }
        row["selected_from_latest_artifact"] = source_type in {
            SelectionSourceType.LATEST_RANKED_CANDIDATE.value,
            SelectionSourceType.LATEST_ARTIFACT_ONLY.value,
            SelectionSourceType.CURRENT_EMAIL_SECTION.value,
        }
        row["selected_from_previous_email"] = source_type in {
            SelectionSourceType.CURRENT_EMAIL_SECTION.value,
            SelectionSourceType.PREVIOUS_EMAIL_FALLBACK.value,
        }
        row["fallback_used"] = source_type not in LIVE_SOURCE_TYPES
        if row["fallback_used"]:
            row.setdefault("fallback_reason", f"{selection_mode} used {best_pool} after higher-priority pools were unavailable or rejected")
        row["fresh_quote_used"] = _fresh_quote(row)
        row["fresh_news_used"] = _fresh_news(row)
        row["fresh_ohlcv_used"] = _fresh_ohlcv(row)
        row["fresh_technical_rebuild_used"] = bool(row.get("technical_refresh_status") in {"fresh", "rebuilt", "succeeded"} or source_type == SelectionSourceType.FRESH_TECHNICAL_COMPOSITE.value)
        row["plan_repaired_today"] = bool(row.get("fill_repair_generated_plan") or row.get("plan_repaired_today") or str(row.get("plan_source") or "").lower() in {"repaired", "rebuilt"})
        row["current_price_revalidated"] = bool(row.get("current_price") and row.get("fresh_quote_used"))
        row["readiness_recalculated"] = bool(row.get("ready_to_enter_status") or row.get("actionability_status") or row.get("readiness_badge"))
        output.append(row)
    output.sort(key=lambda row: (_priority_sort(row, selection_mode), _score_sort(row), _rank_sort(row)))
    return output


def source_type_for_pool(pool_name: str) -> str:
    return SOURCE_TYPE_BY_POOL.get(pool_name, SelectionSourceType.UNKNOWN.value)


def source_label(source_type: str, pool_name: str = "") -> str:
    labels = {
        SelectionSourceType.LIVE_GAINER.value: "live gainer",
        SelectionSourceType.LIVE_MARKET_GAINER.value: "live market gainer",
        SelectionSourceType.LIVE_QUOTE_COMPUTED_MOVER.value: "quote-computed mover",
        SelectionSourceType.LIVE_QUOTE_REFRESHED_SETUP.value: "quote-refreshed setup",
        SelectionSourceType.LIVE_OHLCV_REBUILT_SETUP.value: "OHLCV-rebuilt setup",
        SelectionSourceType.REPAIRED_RESEARCH_PLAN.value: "repaired plan",
        SelectionSourceType.FRESH_TECHNICAL_COMPOSITE.value: "technical composite",
        SelectionSourceType.FRESH_EMERGING_RANKED.value: "fresh emerging ranked",
        SelectionSourceType.FRESH_EMERGING_DIAGNOSTICS.value: "fresh emerging diagnostics",
        SelectionSourceType.CORE_WATCHLIST.value: "core watchlist",
        SelectionSourceType.RESEARCH_PLAN_CANDIDATE.value: "research plan",
        SelectionSourceType.LATEST_RANKED_CANDIDATE.value: "latest ranked artifact",
        SelectionSourceType.LOCAL_CACHE_COMPUTED.value: "local cache computed",
        SelectionSourceType.CURRENT_EMAIL_SECTION.value: "previous email section",
        SelectionSourceType.PREVIOUS_EMAIL_FALLBACK.value: "previous email fallback",
        SelectionSourceType.LATEST_ARTIFACT_ONLY.value: "latest artifact",
        SelectionSourceType.STALE_CACHE.value: "stale cache",
    }
    return labels.get(source_type, pool_name or "unknown")


def _available_pools(row: dict[str, Any]) -> list[str]:
    pools: list[str] = []
    raw = row.get("available_source_pools")
    if isinstance(raw, list):
        pools.extend(str(value) for value in raw if value)
    pool = str(row.get("selected_source_pool") or row.get("fill_pool_name") or row.get("mover_fill_source") or "").strip()
    if pool:
        pools.append(pool)
    output: list[str] = []
    for pool_name in pools:
        if pool_name and pool_name not in output:
            output.append(pool_name)
    return output or ["unknown"]


def _best_pool(available: list[str], priority: dict[str, int], row: dict[str, Any]) -> str:
    current = str(row.get("selected_source_pool") or row.get("fill_pool_name") or row.get("mover_fill_source") or "unknown")
    if not available:
        return current
    return sorted(available, key=lambda pool_name: (priority.get(pool_name, 10_000), available.index(pool_name)))[0]


def _priority_sort(row: dict[str, Any], selection_mode: str) -> int:
    value = row.get("selection_sort_priority")
    return int(value) if value is not None else 10_000


def _score_sort(row: dict[str, Any]) -> float:
    score = _number(row.get("final_selection_score"))
    if score is None:
        score = _number(row.get("final_setup_score")) or _number(row.get("actionability_score")) or _number(row.get("mover_score")) or 0.0
    return -float(score)


def _rank_sort(row: dict[str, Any]) -> int:
    return int(_number(row.get("rank_after_news")) or _number(row.get("rank_before_sector_balance")) or _number(row.get("rank")) or 9999)


def _fresh_quote(row: dict[str, Any]) -> bool:
    status = str(row.get("quote_freshness_status") or row.get("price_freshness") or row.get("freshness_status") or "").lower()
    return status in {"fresh", "realtime", "real-time", "live", "cache_fresh", "provider_fresh"} or bool(row.get("current_price") and not status)


def _fresh_news(row: dict[str, Any]) -> bool:
    status = str(row.get("news_gate_status") or "").lower()
    return bool(row.get("latest_news_checked")) and status in {"passed", "warning"}


def _fresh_ohlcv(row: dict[str, Any]) -> bool:
    status = str(row.get("ohlcv_freshness_status") or row.get("technical_freshness_status") or "").lower()
    return status in {"fresh", "rebuilt", "cache_fresh", "provider_fresh"}


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None
