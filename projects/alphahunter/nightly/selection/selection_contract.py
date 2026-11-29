"""Selection evidence construction."""

from __future__ import annotations

from typing import Any

from .pool_ordering import source_label
from .selection_source_types import SelectionEvidence


def build_selection_evidence(item: dict[str, Any], *, section: str, selection_mode: str) -> dict[str, Any]:
    ticker = str(item.get("ticker") or "").upper()
    pool = str(item.get("selected_source_pool") or item.get("fill_pool_name") or item.get("mover_fill_source") or "unknown")
    source_type = str(item.get("selected_source_type") or "unknown")
    final_score = _number(item.get("final_selection_score"))
    reason = str(item.get("selected_reason") or "").strip()
    if not reason:
        reason = _default_reason(item, section=section, selection_mode=selection_mode, pool=pool, source_type=source_type)
    evidence = SelectionEvidence(
        ticker=ticker,
        section=section,
        selected_source_pool=pool,
        selected_source_type=source_type,
        selected_reason=reason,
        source_rank=_int(item.get("selection_source_rank") or item.get("rank_before_sector_balance") or item.get("rank")),
        source_score=_number(item.get("base_selection_score") or item.get("final_setup_score") or item.get("mover_score")),
        final_score=final_score,
        live_market_data_used=bool(item.get("live_market_data_used")),
        fresh_quote_used=bool(item.get("fresh_quote_used")),
        fresh_news_used=bool(item.get("fresh_news_used")),
        fresh_ohlcv_used=bool(item.get("fresh_ohlcv_used")),
        fresh_technical_rebuild_used=bool(item.get("fresh_technical_rebuild_used")),
        plan_repaired_today=bool(item.get("plan_repaired_today")),
        current_price_revalidated=bool(item.get("current_price_revalidated")),
        readiness_recalculated=bool(item.get("readiness_recalculated")),
        selected_from_cache=bool(item.get("selected_from_cache")),
        selected_from_latest_artifact=bool(item.get("selected_from_latest_artifact")),
        selected_from_previous_email=bool(item.get("selected_from_previous_email")),
        fallback_used=bool(item.get("fallback_used")),
        fallback_reason=str(item.get("fallback_reason") or ""),
        quote_provider=str(item.get("quote_provider") or item.get("price_provider") or item.get("provider") or ""),
        quote_freshness=str(item.get("quote_freshness_status") or item.get("price_freshness") or item.get("freshness_status") or ""),
        news_provider=str(item.get("news_provider_used") or item.get("news_provider") or ""),
        news_gate_status=str(item.get("news_gate_status") or ""),
        ohlcv_provider=str(item.get("ohlcv_provider") or ""),
        ohlcv_freshness=str(item.get("ohlcv_freshness_status") or item.get("technical_freshness_status") or ""),
        plan_source=str(item.get("plan_source") or item.get("setup_score_source") or ("repaired_today" if item.get("plan_repaired_today") else "")),
        plan_status=str(item.get("plan_status") or item.get("actionability_status") or item.get("ready_to_enter_status") or ""),
        is_repeat_pick=bool(item.get("is_repeat_pick")),
        repeat_count_2d=int(item.get("repeat_count_2d") or 0),
        repeat_count_7d=int(item.get("repeat_count_7d") or 0),
        last_selected_at=str(item.get("last_selected_at") or ""),
        last_selected_section=str(item.get("last_selected_section") or ""),
        repeat_reason=str(item.get("repeat_reason") or ""),
        repeat_allowed_reason=str(item.get("repeat_allowed_reason") or ""),
        warnings=list(item.get("selection_warnings") or []),
        blockers=list(item.get("selection_blockers") or item.get("blockers") or []),
    )
    return evidence.to_dict()


def attach_selection_evidence(items: list[dict[str, Any]], *, section: str, selection_mode: str) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for item in items:
        row = dict(item)
        evidence = build_selection_evidence(row, section=section, selection_mode=selection_mode)
        row["selection_evidence"] = evidence
        for key in (
            "selected_source_pool",
            "selected_source_type",
            "selected_reason",
            "live_market_data_used",
            "fresh_quote_used",
            "fresh_news_used",
            "fresh_ohlcv_used",
            "plan_repaired_today",
            "is_repeat_pick",
            "repeat_count_2d",
            "repeat_count_7d",
            "repeat_allowed_reason",
        ):
            row[key] = evidence.get(key)
        row["selection_badge"] = selection_badge_text(row)
        output.append(row)
    return output


def selection_badge_text(item: dict[str, Any]) -> str:
    source_type = str(item.get("selected_source_type") or "")
    pool = str(item.get("selected_source_pool") or "")
    source = source_label(source_type, pool)
    if item.get("is_repeat_pick"):
        reason = str(item.get("repeat_allowed_reason") or "no fresh reason")
        repeat = f"Repeated - {reason}"
    else:
        repeat = "New today"
    quote = "fresh quote yes" if item.get("fresh_quote_used") else "fresh quote no"
    news = "fresh news yes" if item.get("fresh_news_used") else "fresh news no"
    ohlcv = "fresh OHLCV yes" if item.get("fresh_ohlcv_used") else "fresh OHLCV no"
    return f"Source: {source}; {repeat}; {quote}; {news}; {ohlcv}"


def _default_reason(item: dict[str, Any], *, section: str, selection_mode: str, pool: str, source_type: str) -> str:
    source = source_label(source_type, pool)
    score = item.get("final_selection_score")
    if selection_mode == "live-first":
        return f"Selected for {section} from {source} after live-first source ordering, gate checks, and repeat adjustment; final score {score}."
    return f"Selected for {section} from {source} in {selection_mode} mode; final score {score}."


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _int(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None else None
