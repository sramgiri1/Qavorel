"""Quality checks for live-first selection behavior."""

from __future__ import annotations

from typing import Any

from .pool_ordering import LIVE_SOURCE_TYPES


def evaluate_section_quality(
    *,
    section: str,
    selection_mode: str,
    selected: list[dict[str, Any]],
    pool_order_used: list[str],
    pools_scanned: list[dict[str, Any]],
    require_live_selection_sources: bool = False,
) -> dict[str, Any]:
    warnings: list[str] = []
    failures: list[str] = []
    selected_sources = [str(item.get("selected_source_pool") or "") for item in selected]
    selected_types = [str(item.get("selected_source_type") or "") for item in selected]
    current_email_index = _index(pool_order_used, "current_email_section")
    live_indexes = [_index(pool_order_used, name) for name in pool_order_used if name.startswith("live_") or name in {"live_gainers", "live_market_gainers"}]
    if selection_mode == "live-first":
        if current_email_index is not None and any(index is not None and current_email_index < index for index in live_indexes):
            failures.append("current_email_section appears before live pools in live-first pool order")
        if "current_email_section" in selected_sources:
            warnings.append("current_email_section was used in live-first mode; this is a fallback source.")
        if selected and sum(1 for source_type in selected_types if source_type not in LIVE_SOURCE_TYPES) > len(selected) / 2:
            warnings.append("More than half of selected tickers came from cache/latest/fallback sources in live-first mode.")
        local_only = bool(selected) and not any(source_type in LIVE_SOURCE_TYPES for source_type in selected_types)
        if local_only:
            warnings.append(f"Live mode requested, but {section} used local-only source. Results may repeat prior picks.")
            if require_live_selection_sources:
                failures.append("strict live source requirement failed: selected tickers were local/latest only")
        missing_evidence = [item.get("ticker") for item in selected if not item.get("selection_evidence")]
        if missing_evidence:
            failures.append("selected ticker lacks selection evidence: " + ", ".join(str(value) for value in missing_evidence))
    repeat_count = sum(1 for item in selected if item.get("is_repeat_pick"))
    if selected and repeat_count > len(selected) / 2:
        warnings.append("More than half of selected tickers are repeats.")
    return {
        "section": section,
        "selection_mode": selection_mode,
        "quality_result": "failed_strict_live_source_requirement" if failures else "live_first_with_fallback" if warnings else "live_first_confirmed" if selection_mode == "live-first" else "passed",
        "warnings": warnings,
        "failures": failures,
        "selected_sources": selected_sources,
        "pools_scanned": pools_scanned,
    }


def _index(values: list[str], target: str) -> int | None:
    try:
        return values.index(target)
    except ValueError:
        return None
