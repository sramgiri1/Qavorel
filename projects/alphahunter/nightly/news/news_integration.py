"""Integration runner for M14 News and Catalyst Intelligence Lite."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .catalyst_classifier import classify_news_items
from .catalyst_rules import load_rules
from .catalyst_scoring import score_catalyst
from .news_config import load_news_config
from .news_dedup import deduplicate_news
from .news_fetcher import collect_news_tickers, fetch_news_for_tickers
from .news_relevance import score_materiality, score_relevance
from .news_report import build_summary, write_news_outputs


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_news(config_path: str | Path | None = None, *, refresh_cache: bool = False, client: Any | None = None) -> dict[str, Any]:
    config = load_news_config(config_path)
    generated_at = utc_now()
    warnings: list[str] = []
    errors: list[str] = []
    tickers, contexts = collect_news_tickers(config, warnings)
    news_items, provider_status = fetch_news_for_tickers(tickers, config, client=client, fetched_at=generated_at, warnings=warnings, errors=errors)
    rules = load_rules()
    unique_items = deduplicate_news(news_items)
    classified = classify_news_items(unique_items, rules)
    for item in classified:
        context = contexts.get(item.ticker, {})
        item.relevance_score = score_relevance(item, str(context.get("company_name") or ""))
        item.materiality_score = score_materiality(
            item,
            rules,
            volume_confirmation=bool(context.get("volume_confirmation")),
            breakout_confirmation=bool(context.get("breakout_confirmation")),
        )
    catalysts = _build_catalysts(classified, contexts, config, generated_at)
    max_per_ticker = int(config.get("limits", {}).get("max_catalysts_per_ticker", 5))
    catalysts = _limit_catalysts(catalysts, max_per_ticker)
    news_dicts = [item.to_dict() for item in classified]
    catalyst_dicts = catalysts
    summary = build_summary(generated_at, config, tickers, news_dicts, catalyst_dicts, provider_status, warnings, errors)
    payload = {
        "generated_at": generated_at,
        "news_system_name": config.get("news_system_name", "alphahunter_m14_news_catalyst_lite"),
        "tickers": tickers,
        "news_items": news_dicts,
        "catalysts": catalyst_dicts,
        "summary": summary,
        "provider_status": provider_status,
        "warnings": warnings,
        "errors": errors,
        "output_paths": {},
    }
    paths = write_news_outputs(payload, config)
    summary["output_paths"] = paths
    payload["summary"] = summary
    payload["output_paths"] = paths
    return payload


def write_news_error(config_path: str | Path | None, exc: Exception) -> str:
    config = load_news_config(config_path)
    output = config["output"]
    path = resolve_path(output["news_dir"]) / "latest_news_error.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": utc_now(), "error": type(exc).__name__, "message": str(exc)}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(path)


def load_catalyst_metadata(path_value: str | Path | None = None) -> dict[str, list[dict[str, Any]]]:
    path = resolve_path(path_value or "projects/alphahunter/output/nightly/news/latest_catalysts.json")
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    rows = payload.get("catalysts", payload if isinstance(payload, list) else [])
    output: dict[str, list[dict[str, Any]]] = {}
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and row.get("ticker"):
                output.setdefault(str(row["ticker"]).upper(), []).append(row)
    return output


def _build_catalysts(items: list[Any], contexts: dict[str, dict[str, Any]], config: dict[str, Any], generated_at: str) -> list[dict[str, Any]]:
    catalysts: list[dict[str, Any]] = []
    min_relevance = float(config.get("classification", {}).get("minimum_relevance_score", 0.35))
    min_materiality = float(config.get("classification", {}).get("minimum_materiality_score", 0.40))
    for item in items:
        if not item.catalyst_categories:
            continue
        if item.relevance_score < min_relevance or item.materiality_score < min_materiality:
            continue
        context = contexts.get(item.ticker, {})
        positive_impact, risk_impact = score_catalyst(
            item,
            config.get("scoring", {}),
            volume_confirmation=bool(context.get("volume_confirmation")),
            breakout_confirmation=bool(context.get("breakout_confirmation")),
        )
        for category in item.catalyst_categories:
            risk_category = category in item.risk_categories or risk_impact < 0
            catalysts.append(
                {
                    "catalyst_id": f"{item.ticker}_{category}_{item.news_id}",
                    "ticker": item.ticker,
                    "company_name": context.get("company_name") or item.ticker,
                    "generated_at": generated_at,
                    "category": category,
                    "sentiment_label": item.sentiment_label,
                    "title": item.title,
                    "summary": item.summary,
                    "publisher": item.publisher,
                    "published_at": item.published_at,
                    "url": item.url,
                    "age_days": item.age_days,
                    "relevance_score": item.relevance_score,
                    "materiality_score": item.materiality_score,
                    "catalyst_score_impact": 0.0 if risk_category else positive_impact,
                    "risk_score_impact": risk_impact if risk_category else 0.0,
                    "matched_keywords": item.matched_keywords,
                    "supporting_news_ids": [item.news_id],
                    "volume_confirmation": bool(context.get("volume_confirmation")),
                    "breakout_confirmation": bool(context.get("breakout_confirmation")),
                    "manual_review_required": bool(item.manual_review_required),
                    "source_provider": item.source_provider,
                    "notes": ["rule_based_classification"],
                }
            )
    return catalysts


def _limit_catalysts(catalysts: list[dict[str, Any]], max_per_ticker: int) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    output: list[dict[str, Any]] = []
    sorted_items = sorted(catalysts, key=lambda item: (item.get("materiality_score", 0), abs(item.get("catalyst_score_impact", 0)) + abs(item.get("risk_score_impact", 0))), reverse=True)
    for item in sorted_items:
        ticker = item.get("ticker", "")
        counts[ticker] = counts.get(ticker, 0) + 1
        if counts[ticker] <= max_per_ticker:
            output.append(item)
    return output

