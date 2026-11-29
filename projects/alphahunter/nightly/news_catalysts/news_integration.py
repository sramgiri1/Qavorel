"""Integration helpers for applying news catalyst gates to Qavorel outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .news_config import NewsCatalystConfig
from .news_gate import apply_summary_to_candidate, build_news_gate
from .news_quality import build_news_quality
from .news_renderer import write_news_outputs
from .news_types import utc_now


OUTPUT_DIR = resolve_path("projects/alphahunter/output/nightly/news_catalysts")


def run_news_catalyst_gate_for_candidates(
    candidates: list[dict[str, Any]],
    *,
    config: NewsCatalystConfig,
    provider_config: dict[str, Any] | None = None,
    context: str = "final_candidates",
) -> dict[str, Any]:
    tickers = [str(item.get("ticker") or "").upper() for item in candidates if isinstance(item, dict)]
    gate = build_news_gate(tickers, config=config, provider_config=provider_config)
    summaries = gate.get("summaries", {})
    for candidate in candidates:
        ticker = str(candidate.get("ticker") or "").upper()
        summary = summaries.get(ticker)
        if summary:
            apply_summary_to_candidate(
                candidate,
                summary,
                allow_unavailable_override=config.allow_sandbox_with_news_unavailable,
                allow_severe_negative_override=config.allow_sandbox_with_severe_negative_news,
            )
    rerank_rows = _apply_news_score_to_candidates(candidates)
    payload = {
        "generated_at": utc_now(),
        "mode": "news_catalyst_gate",
        "context": context,
        "provider_mode": config.provider_mode,
        "attempted": bool(config.enabled),
        "config": config.to_dict(),
        "summaries": summaries,
        "events_by_ticker": gate.get("events", {}),
        "diagnostics": gate.get("diagnostics", []),
        "provider_routing": gate.get("routing", {}),
        "rerank": rerank_rows,
        "news_provider_calls_made": gate.get("news_provider_calls_made", 0),
    }
    payload["quality"] = build_news_quality(payload)
    paths = write_news_outputs(payload, OUTPUT_DIR)
    payload["output_paths"] = paths
    return payload


def apply_news_gate_to_sp500_payload(
    sp500_payload: dict[str, Any],
    *,
    config: NewsCatalystConfig,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    candidates = _candidate_refs(sp500_payload)
    news_payload = run_news_catalyst_gate_for_candidates(candidates, config=config, provider_config=provider_config, context="sp500_nightly")
    news_payload["rerank"] = _rerank_sp500_payload(sp500_payload)
    news_payload["quality"] = build_news_quality(news_payload)
    paths = write_news_outputs(news_payload, OUTPUT_DIR)
    news_payload["output_paths"] = paths
    _mark_summary(sp500_payload, news_payload)
    for key in ("picks", "emerging_leaders", "movers"):
        child = sp500_payload.get(key)
        if isinstance(child, dict):
            _mark_summary(child, news_payload)
    _rewrite_sp500_outputs(sp500_payload)
    return news_payload


def apply_news_gate_to_earnings_analysis(
    analysis: dict[str, Any],
    *,
    config: NewsCatalystConfig,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    if isinstance(analysis.get("candidates"), list):
        candidates.extend(item for item in analysis["candidates"] if isinstance(item, dict))
    if isinstance(analysis.get("sp500"), dict):
        candidates.extend(_candidate_refs(analysis["sp500"]))
    news_candidates = [item for item in candidates if item.get("eligible_for_news_check") is not False]
    skipped = [item for item in candidates if item.get("eligible_for_news_check") is False]
    for item in skipped:
        _mark_news_skipped_early_block(item)
    news_payload = run_news_catalyst_gate_for_candidates(news_candidates, config=config, provider_config=provider_config, context="earnings_calendar")
    news_payload["rerank"] = _apply_news_score_to_candidates(candidates)
    news_payload["quality"] = build_news_quality(news_payload)
    paths = write_news_outputs(news_payload, OUTPUT_DIR)
    news_payload["output_paths"] = paths
    analysis["news_catalyst_gate"] = _serializable_news_payload(news_payload)
    analysis.setdefault("diagnostics", {})["news_catalyst_gate"] = {
        "news_provider_calls_made": news_payload.get("news_provider_calls_made", 0),
        "latest_news_checked_count": len([item for item in candidates if item.get("latest_news_checked")]),
        "news_skipped_early_block_count": len(skipped),
        "news_blocked_count": len([item for item in candidates if item.get("news_gate_status") == "blocked"]),
    }
    if isinstance(analysis.get("sp500"), dict):
        _rewrite_sp500_outputs(analysis["sp500"])
    return news_payload


def _mark_news_skipped_early_block(candidate: dict[str, Any]) -> None:
    candidate["latest_news_checked"] = False
    candidate["live_news_verified"] = False
    candidate["provider_status"] = "not_checked_early_block"
    candidate["news_gate_status"] = "not_checked_early_block"
    candidate["news_check_status"] = "not_checked_early_block"
    candidate["news_gate_reason"] = "candidate blocked by quote/liquidity before news check"
    candidate["catalyst_risk_label"] = "News not checked - blocked before news step"
    candidate["catalyst_action"] = "analysis_only"
    candidate["headline_count"] = 0
    candidate["material_headline_count"] = 0


def _candidate_refs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    movers = payload.get("movers", {}) if isinstance(payload.get("movers"), dict) else {}
    picks = payload.get("picks", {}) if isinstance(payload.get("picks"), dict) else payload
    emerging = payload.get("emerging_leaders", {}) if isinstance(payload.get("emerging_leaders"), dict) else {}
    for container, keys in (
        (movers, ("movers", "ranked_candidates")),
        (picks, ("top5", "ranked_candidates", "pending_candidates")),
        (emerging, ("emerging_leaders", "ranked_candidates", "pending_candidates")),
    ):
        for key in keys:
            rows = container.get(key) if isinstance(container, dict) else None
            if isinstance(rows, list):
                refs.extend(item for item in rows if isinstance(item, dict))
    return _dedupe_refs(refs)


def _apply_news_score_to_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, candidate in enumerate(candidates, start=1):
        base = _base_setup_score(candidate)
        catalyst = _number(candidate.get("catalyst_score"))
        if catalyst is None:
            catalyst = 30.0
        freshness = _news_freshness_score(candidate)
        penalty = _number(candidate.get("catalyst_risk_penalty")) or 0.0
        final = max(0.0, min(100.0, base * 0.70 + catalyst * 0.20 + freshness * 0.10 - penalty))
        candidate.setdefault("base_setup_score", round(base, 2))
        candidate["final_setup_score"] = round(final, 2)
        candidate["news_freshness_score"] = round(freshness, 2)
        candidate.setdefault("rank_before_news", candidate.get("rank") or candidate.get("display_rank") or candidate.get("pending_rank") or index)
        rows.append(_rerank_row(candidate))
    rows.sort(key=lambda item: item.get("final_setup_score") or 0, reverse=True)
    for rank, row in enumerate(rows, start=1):
        row["rank_after_news"] = rank
    ticker_to_rank = {str(row.get("ticker") or "").upper(): row["rank_after_news"] for row in rows}
    for candidate in candidates:
        ticker = str(candidate.get("ticker") or "").upper()
        if ticker in ticker_to_rank:
            candidate["rank_after_news"] = ticker_to_rank[ticker]
    return rows


def _rerank_sp500_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    picks = payload.get("picks") if isinstance(payload.get("picks"), dict) else payload if payload.get("mode") == "sp500_top5" else None
    if picks:
        rows.extend(_rerank_pick_container(picks, list_key="top5", score_key="top5_score"))
    emerging = payload.get("emerging_leaders") if isinstance(payload.get("emerging_leaders"), dict) else None
    if emerging and emerging.get("mode") == "emerging_leaders":
        rows.extend(_rerank_pick_container(emerging, list_key="emerging_leaders", score_key="emerging_score"))
    return rows


def _rerank_pick_container(container: dict[str, Any], *, list_key: str, score_key: str) -> list[dict[str, Any]]:
    requested = int(container.get("top_n_requested") or container.get("summary", {}).get("top_n_requested") or 5)
    pool = _dedupe_by_ticker(
        [
            item
            for key in (list_key, "ranked_candidates")
            for item in container.get(key, [])
            if isinstance(item, dict)
        ]
    )
    rerank_rows = _apply_news_score_to_candidates(pool)
    eligible = [item for item in pool if str(item.get("news_gate_status") or "").lower() != "blocked"]
    eligible.sort(key=lambda item: item.get("final_setup_score") or 0, reverse=True)
    selected = eligible[:requested]
    for index, item in enumerate(selected, start=1):
        item["rank"] = index
        item["display_rank"] = index
    container[list_key] = [dict(item) for item in selected]
    ranked = [dict(item) for item in eligible[:50]]
    for index, item in enumerate(ranked, start=1):
        item["rank_after_news"] = index
    container["ranked_candidates"] = ranked
    summary = container.setdefault("summary", {})
    summary["news_rerank_applied"] = True
    summary["news_blocked_tickers"] = [item.get("ticker") for item in pool if item.get("news_gate_status") == "blocked"]
    summary["news_reranked_tickers"] = [item.get("ticker") for item in selected]
    if list_key == "top5":
        container["complete_setup_count"] = len(selected)
        container["candidates_selected"] = len(selected)
        summary["complete_setup_count"] = len(selected)
        summary["candidates_selected"] = len(selected)
        summary["deep_dive_tickers"] = [item.get("ticker") for item in selected]
    elif list_key == "emerging_leaders":
        container["complete_count"] = len(selected)
        summary["emerging_complete_count"] = len(selected)
        summary["emerging_selected_tickers"] = [item.get("ticker") for item in selected]
    for row in rerank_rows:
        row["section"] = list_key
        row["base_score_key"] = score_key
    return rerank_rows


def _dedupe_by_ticker(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        output.append(row)
    return output


def _rerank_row(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": candidate.get("ticker"),
        "base_setup_score": candidate.get("base_setup_score"),
        "catalyst_score": candidate.get("catalyst_score"),
        "news_freshness_score": candidate.get("news_freshness_score"),
        "catalyst_risk_penalty": candidate.get("catalyst_risk_penalty"),
        "final_setup_score": candidate.get("final_setup_score"),
        "rank_before_news": candidate.get("rank_before_news"),
        "rank_after_news": candidate.get("rank_after_news"),
        "news_gate_status": candidate.get("news_gate_status"),
        "catalyst_action": candidate.get("catalyst_action"),
        "provider_status": candidate.get("provider_status"),
        "news_provider_used": candidate.get("news_provider_used"),
        "sandbox_eligible_before_news": _sandbox_eligible_before_news(candidate),
        "sandbox_eligible_after_news": bool(candidate.get("sandbox_news_gate_passed")),
        "blocked_reason": candidate.get("news_gate_reason") if candidate.get("news_gate_status") in {"blocked", "unavailable", "stale"} else "",
    }


def _base_setup_score(candidate: dict[str, Any]) -> float:
    for key in ("base_setup_score", "top5_score", "emerging_score", "setup_quality_score", "core_watchlist_score", "score"):
        value = _number(candidate.get(key))
        if value is not None:
            return max(0.0, min(100.0, value))
    return 50.0


def _news_freshness_score(candidate: dict[str, Any]) -> float:
    status = str(candidate.get("provider_status") or candidate.get("news_gate_status") or "").lower()
    if status in {"succeeded", "no_results", "cache_fresh", "passed", "warning"}:
        return 100.0
    if status in {"cache_stale", "stale"}:
        return 25.0
    return 0.0


def _sandbox_eligible_before_news(candidate: dict[str, Any]) -> bool:
    status = str(candidate.get("readiness_badge") or candidate.get("plan_status") or candidate.get("actionability_status") or "").lower()
    return any(marker in status for marker in ("ready", "entry zone active", "breakout active", "support entry active", "retest entry active"))


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("$", "").replace(",", "").replace("R", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _dedupe_refs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[int] = set()
    output: list[dict[str, Any]] = []
    for row in rows:
        marker = id(row)
        if marker in seen:
            continue
        seen.add(marker)
        output.append(row)
    return output


def _mark_summary(payload: dict[str, Any], news_payload: dict[str, Any]) -> None:
    summary = payload.setdefault("summary", {})
    summaries = news_payload.get("summaries", {})
    summary.update(
        {
            "news_catalyst_check_enabled": True,
            "news_provider_calls_made": news_payload.get("news_provider_calls_made", 0),
            "latest_news_checked_count": sum(1 for item in summaries.values() if getattr(item, "latest_news_checked", False)),
            "news_unavailable_count": sum(1 for item in summaries.values() if getattr(item, "news_gate_status", "") == "unavailable"),
            "news_stale_count": sum(1 for item in summaries.values() if getattr(item, "news_gate_status", "") == "stale"),
            "news_blocked_count": sum(1 for item in summaries.values() if getattr(item, "news_gate_status", "") == "blocked"),
            "news_gate_blocked_tickers": [ticker for ticker, item in summaries.items() if getattr(item, "news_gate_status", "") == "blocked"],
            "news_catalyst_output_paths": news_payload.get("output_paths", {}),
        }
    )


def _rewrite_sp500_outputs(payload: dict[str, Any]) -> None:
    from projects.alphahunter.nightly.core_watchlist.top5_selector import write_sp500_top5_outputs
    from projects.alphahunter.nightly.emerging_leaders.emerging_renderer import write_emerging_outputs

    picks = payload.get("picks") if isinstance(payload.get("picks"), dict) else None
    if picks:
        paths = picks.get("output_paths", {}) if isinstance(picks.get("output_paths"), dict) else {}
        output_dir = Path(paths.get("sp500_top5_json", "projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top5.json")).parent
        write_sp500_top5_outputs(picks, output_dir=output_dir)
    elif payload.get("mode") == "sp500_top5":
        paths = payload.get("output_paths", {}) if isinstance(payload.get("output_paths"), dict) else {}
        output_dir = Path(paths.get("sp500_top5_json", "projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top5.json")).parent
        write_sp500_top5_outputs(payload, output_dir=output_dir)
    emerging = payload.get("emerging_leaders") if isinstance(payload.get("emerging_leaders"), dict) else None
    if emerging and emerging.get("mode") == "emerging_leaders":
        write_emerging_outputs(emerging, None)


def _serializable_news_payload(payload: dict[str, Any]) -> dict[str, Any]:
    clean = {key: value for key, value in payload.items() if key not in {"summaries", "events_by_ticker"}}
    clean["summaries"] = [value.to_dict() if hasattr(value, "to_dict") else value for value in payload.get("summaries", {}).values()]
    clean["events"] = [
        event.to_dict() if hasattr(event, "to_dict") else event
        for rows in payload.get("events_by_ticker", {}).values()
        for event in rows
    ]
    return clean
