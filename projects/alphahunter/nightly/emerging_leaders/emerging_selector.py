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
    analysis_tickers = _analysis_universe_tickers(config)
    if analysis_tickers:
        rows = [row for row in rows if str(row.get("ticker") or "").upper() in analysis_tickers]
    from projects.alphahunter.nightly.ranking import score_rank_key

    rows.sort(key=lambda row: score_rank_key(row.get("emerging_rank_score") or row.get("core_watchlist_score"), row.get("ticker")))
    pool_size = min(max(pool_size, top_n), max_pool)
    reserved_non_sp500 = min(len([row for row in rows if not row.get("sp500_member", True)]), max(10, pool_size // 3))
    candidates = []
    diagnostics = []
    themes = Counter(map_theme(row) for row in rows)
    limit = min(pool_size, max_pool, len(rows))
    selected_pool = _bounded_pool(rows, limit, reserved_non_sp500)
    complete_count = 0
    considered = 0
    for row in selected_pool:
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
    from projects.alphahunter.nightly.ranking import score_rank_key

    candidates.sort(key=lambda item: score_rank_key(item.get("emerging_score"), item.get("ticker")))
    ranked_candidates = []
    for index, item in enumerate(candidates, start=1):
        ranked = dict(item)
        ranked["rank"] = index
        ranked["rank_before_sector_balance"] = index
        ranked_candidates.append(ranked)
    selected, sector_notes = _select_emerging_final(candidates, top_n, universe=universe, config=config)
    previous_tickers = _previous_emerging_tickers(config)
    if previous_tickers:
        from projects.alphahunter.nightly.ranking import apply_top_n_retention

        selected = apply_top_n_retention(candidates, previous_tickers, score_key="emerging_score", top_n=top_n, selected=selected)
    for index, item in enumerate(selected, start=1):
        item["rank"] = index
    pending = sorted(
        (item for item in diagnostics if item.get("candidate")),
        key=lambda item: score_rank_key(item.get("candidate", {}).get("emerging_score"), item.get("ticker")),
    )[:10]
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


def _analysis_universe_tickers(config: dict[str, Any]) -> set[str]:
    inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
    core_path = str(inputs.get("core_watchlist_json") or "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json")
    if "output/nightly/core_watchlist" not in core_path.replace("\\", "/") and not inputs.get("analysis_universe_json"):
        return set()
    path_value = inputs.get("analysis_universe_json") or "projects/alphahunter/output/nightly/core_watchlist/latest_analysis_universe.json"
    from ..config import resolve_path

    path = resolve_path(path_value)
    if not path.exists():
        return set()
    try:
        import json

        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    rows = payload.get("candidates") or payload.get("top_25") or [] if isinstance(payload, dict) else []
    return {str(row.get("ticker") or "").upper() for row in rows if isinstance(row, dict) and row.get("ticker")}


def _bounded_pool(rows: list[dict[str, Any]], limit: int, reserved_non_sp500: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    non_sp500 = [row for row in rows if not row.get("sp500_member", True)]
    sp500 = [row for row in rows if row.get("sp500_member", True)]
    reserved = min(reserved_non_sp500, len(non_sp500), limit)
    selected = sp500[: max(0, limit - reserved)] + non_sp500[:reserved]
    if len(selected) < limit:
        seen = {str(row.get("ticker") or "").upper() for row in selected}
        for row in rows:
            ticker = str(row.get("ticker") or "").upper()
            if ticker in seen:
                continue
            selected.append(row)
            seen.add(ticker)
            if len(selected) >= limit:
                break
    from projects.alphahunter.nightly.ranking import score_rank_key

    selected.sort(key=lambda row: score_rank_key(row.get("emerging_rank_score") or row.get("core_watchlist_score"), row.get("ticker")))
    return selected[:limit]


def _eligible_rows(rows: list[dict[str, Any]], config: dict[str, Any], *, universe: str | None = None) -> list[dict[str, Any]]:
    universe_config = config.get("universe", {}) if isinstance(config.get("universe"), dict) else {}
    min_price = float(universe_config.get("minimum_price", 3) or 3)
    min_market_cap = float(universe_config.get("minimum_market_cap", 500_000_000) or 500_000_000)
    max_market_cap = _num(universe_config.get("maximum_market_cap"))
    mode = str(universe or universe_config.get("primary") or "market").lower()
    # Market, all, and sandbox sp500_plus_emerging stay non-S&P even if a copied
    # config still says include_sp500=true. Only explicit sp500/core50 universes
    # keep S&P members.
    include_sp500 = mode in {"sp500", "core50"}
    result = []
    for row in rows:
        price = _num(row.get("latest_price"))
        market_cap = _num(row.get("market_cap"))
        if price is not None and price < min_price:
            continue
        if market_cap is not None and market_cap < min_market_cap:
            continue
        if max_market_cap is not None and market_cap is not None and market_cap > max_market_cap:
            continue
        if universe == "sp500" and not row.get("sp500_member", True):
            continue
        if universe == "core50" and not row.get("core_watchlist_score"):
            continue
        if not include_sp500 and row.get("sp500_member", True) and mode not in {"sp500", "core50"}:
            continue
        result.append(row)
    return result


def _select_emerging_final(
    candidates: list[dict[str, Any]],
    top_n: int,
    *,
    universe: str | None,
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    universe_config = config.get("universe", {}) if isinstance(config.get("universe"), dict) else {}
    mode = str(universe or universe_config.get("primary") or "market").lower()
    prefer_non_sp500 = mode not in {"sp500", "core50"}
    notes: list[str] = []
    pool = candidates
    if prefer_non_sp500:
        non_sp500 = [item for item in candidates if not item.get("sp500_member", True)]
        if len(non_sp500) >= top_n:
            pool = non_sp500
        elif non_sp500:
            pool = non_sp500 + [item for item in candidates if item.get("sp500_member", True)]
            notes.append("Emerging Leaders filled remaining slots with S&P 500 names because fewer than requested non-S&P complete candidates were available.")
    selected, sector_notes = _sector_balanced(pool, top_n)
    return selected, notes + sector_notes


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


def _previous_emerging_tickers(config: dict[str, Any]) -> list[str]:
    output = config.get("output", {}) if isinstance(config.get("output"), dict) else {}
    path_value = output.get("latest_emerging_leaders_json") or "projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders.json"
    from ..config import resolve_path
    from ..core_watchlist.nightly_bootstrap import trading_session_date
    from ..core_watchlist.top5_selector import _payload_session, _read_json

    latest = resolve_path(path_value)
    prior = latest.with_name("prior_session_emerging_leaders.json")
    payload = _read_json(latest)
    session = trading_session_date()
    current_session = _payload_session(payload)
    if payload and current_session == session and prior.exists():
        payload = _read_json(prior)
    elif payload and current_session and current_session != session:
        prior.write_text(__import__("json").dumps(payload), encoding="utf-8")
    rows = payload.get("emerging_leaders") if isinstance(payload, dict) else []
    return [str(item.get("ticker") or "").upper() for item in rows or [] if isinstance(item, dict) and item.get("ticker")]


def _utc_now() -> str:
    from ..replay_clock import utc_now

    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")
