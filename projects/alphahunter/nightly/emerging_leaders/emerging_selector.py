"""Select complete Emerging Leaders from local outputs."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata

from .emerging_config import load_emerging_config
from .emerging_plan_builder import build_emerging_candidate
from .emerging_universe import load_emerging_context
from .theme_strength import map_theme


def select_emerging_leaders(config: dict[str, Any] | None = None, *, top_n: int | None = None, universe: str | None = None) -> dict[str, Any]:
    config = config or load_emerging_config()
    generated_at = _utc_now()
    selection = config.get("selection", {}) if isinstance(config.get("selection"), dict) else {}
    top_n = int(top_n or selection.get("top_n") or config.get("top_n") or 5)
    pool_size = int(selection.get("candidate_pool_size") or 100)
    max_pool = int(selection.get("max_candidate_pool_size") or 300)
    context = load_emerging_context(config, universe=universe)
    rows = _eligible_rows(context.get("core_rows", []), config, universe=universe)
    rows.sort(key=lambda row: float(row.get("emerging_rank_score") or row.get("core_watchlist_score") or 0), reverse=True)
    if (context.get("universe_meta") or {}).get("broad_universe_merged"):
        limit_cap = max(max_pool, len(rows))
        max_pool = limit_cap
        pool_size = max(pool_size, min(len(rows), max_pool))
    candidates = []
    diagnostics = []
    themes = Counter(map_theme(row) for row in rows)
    limit = min(max(pool_size, top_n), max_pool, len(rows))
    complete_count = 0
    considered = 0
    for row in rows[:limit]:
        considered += 1
        ticker = str(row.get("ticker") or "").upper()
        candidate = build_emerging_candidate(
            row,
            all_rows=rows,
            theme_counts=themes,
            plan=context["plans_by_ticker"].get(ticker),
            signal=context["signals_by_ticker"].get(ticker),
            technical=context["technical_by_ticker"].get(ticker),
            freshness=context["freshness_by_ticker"].get(ticker),
            catalysts=context.get("catalysts", []),
            config=config,
        ).to_dict()
        if candidate.get("completion_status") == "complete":
            candidates.append(candidate)
            complete_count += 1
        else:
            diagnostics.append(_diagnostic(candidate, row))
        if complete_count >= top_n and considered >= pool_size:
            break
    candidates.sort(key=lambda item: item.get("emerging_score") or 0, reverse=True)
    ranked_candidates = []
    for index, item in enumerate(candidates, start=1):
        ranked = dict(item)
        ranked["rank"] = index
        ranked["rank_before_sector_balance"] = index
        ranked_candidates.append(ranked)
    selected, sector_notes = _sector_balanced(candidates, top_n)
    for index, item in enumerate(selected, start=1):
        item["rank"] = index
    pending = sorted((item for item in diagnostics if item.get("candidate")), key=lambda item: item.get("candidate", {}).get("emerging_score") or 0, reverse=True)[:10]
    warnings = list(context.get("warnings", [])) + sector_notes
    errors = list(context.get("errors", []))
    if len(selected) < top_n:
        warnings.append(f"Only {len(selected)} complete emerging leader candidate(s) were available from saved local data; requested {top_n}.")
    summary = {
        **brand_metadata(),
        "generated_at": generated_at,
        "mode": "emerging_leaders",
        "top_n_requested": top_n,
        "universe": universe or config.get("universe", {}).get("primary", "market"),
        "broad_universe_merged": bool((context.get("universe_meta") or {}).get("broad_universe_merged")),
        "broad_universe_added": (context.get("universe_meta") or {}).get("broad_universe_added", 0),
        "watchlist_restricted": bool((context.get("universe_meta") or {}).get("watchlist_restricted")),
        "emerging_candidates_considered": considered,
        "emerging_complete_count": len(selected),
        "emerging_selected_tickers": [item.get("ticker") for item in selected],
        "emerging_rejected_count": len(diagnostics),
        "emerging_top_rejection_reasons": _top_reasons(diagnostics),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "warning_count": len(warnings),
        "error_count": len(errors),
        "warnings": warnings,
        "errors": errors,
    }
    payload = {
        **brand_metadata(),
        "generated_at": generated_at,
        "mode": "emerging_leaders",
        "top_n_requested": top_n,
        "candidates_considered": considered,
        "complete_count": len(selected),
        "emerging_leaders": selected,
        "ranked_candidates": ranked_candidates[:50],
        "pending_candidates": [item.get("candidate", {}) for item in pending],
        "diagnostics": diagnostics,
        "summary": summary,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "warnings": warnings,
        "errors": errors,
    }
    return payload


def _eligible_rows(rows: list[dict[str, Any]], config: dict[str, Any], *, universe: str | None = None) -> list[dict[str, Any]]:
    universe_config = config.get("universe", {}) if isinstance(config.get("universe"), dict) else {}
    min_price = float(universe_config.get("minimum_price", 3) or 3)
    min_market_cap = float(universe_config.get("minimum_market_cap", 500_000_000) or 500_000_000)
    result = []
    for row in rows:
        price = _num(row.get("latest_price"))
        market_cap = _num(row.get("market_cap"))
        if price is not None and price < min_price:
            continue
        if market_cap is not None and market_cap < min_market_cap:
            continue
        if universe == "sp500" and not row.get("sp500_member", True):
            continue
        if universe == "core50" and not row.get("core_watchlist_score"):
            continue
        result.append(row)
    return result


def _sector_balanced(candidates: list[dict[str, Any]], top_n: int) -> tuple[list[dict[str, Any]], list[str]]:
    selected: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    notes: list[str] = []
    for item in candidates:
        sector = str(item.get("sector") or "Unknown")
        if counts[sector] >= 2 and len(candidates) >= top_n:
            continue
        selected.append(item)
        counts[sector] += 1
        if len(selected) >= top_n:
            break
    if len(selected) < top_n:
        selected_tickers = {item.get("ticker") for item in selected}
        for item in candidates:
            if item.get("ticker") in selected_tickers:
                continue
            selected.append(item)
            if len(selected) >= top_n:
                notes.append("Sector diversity relaxed because fewer than requested complete emerging candidates were available.")
                break
    return selected[:top_n], notes


def _diagnostic(candidate: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    reasons = candidate.get("completion_reasons") or ["incomplete_emerging_plan"]
    return {
        "ticker": candidate.get("ticker") or row.get("ticker"),
        "company_name": candidate.get("company_name") or row.get("company_name"),
        "sector": candidate.get("sector") or row.get("sector"),
        "emerging_score": candidate.get("emerging_score"),
        "rejected_reason": reasons[0],
        "completion_reasons": reasons,
        "can_be_repaired_locally": "missing_local_price_history" not in reasons,
        "recommended_fix": _recommended_fix(reasons),
        "candidate": candidate,
    }


def _recommended_fix(reasons: list[str]) -> str:
    if "missing_local_price_history" in reasons:
        return "Populate local OHLCV/provider cache for this ticker; no provider calls are made during email rendering."
    if "missing_atr_check" in reasons:
        return "Run local technical/research plan generation with enough OHLCV history."
    if "invalid_plan_geometry" in reasons:
        return "Review local price history and generated base levels before displaying this candidate."
    return "Candidate can be repaired from local OHLCV if enough saved history is available."


def _top_reasons(diagnostics: list[dict[str, Any]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for item in diagnostics:
        counts[str(item.get("rejected_reason") or "incomplete_emerging_plan")] += 1
    return dict(counts.most_common(5))


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
