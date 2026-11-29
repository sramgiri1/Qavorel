"""Persist M14 news and catalyst outputs."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path


NEWS_DISCLAIMER = "This news and catalyst report is for research workflow prioritization only. It is not investment advice and does not recommend buying, selling, or holding any security. News classification is rule-based and may be incomplete or incorrect."

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"trade\s+now",
    r"enter\s+position",
    r"exit\s+position",
    r"\bguaranteed\b",
    r"sure\s+thing",
    r"will\s+outperform",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def write_news_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config["output"]
    paths = {
        "latest_news_json": resolve_path(output["latest_news_json"]),
        "latest_catalysts_json": resolve_path(output["latest_catalysts_json"]),
        "latest_news_summary_json": resolve_path(output["latest_news_summary_json"]),
        "latest_news_report_md": resolve_path(output["latest_news_report_md"]),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(paths["latest_news_json"], {"generated_at": payload["generated_at"], "news_items": payload.get("news_items", []), "provider_status": payload.get("provider_status", {})})
    _write_json(paths["latest_catalysts_json"], {"generated_at": payload["generated_at"], "catalysts": payload.get("catalysts", [])})
    news_dir = resolve_path(output["news_dir"])
    history_dir = news_dir / "history"
    ticker_dir = news_dir / "tickers"
    history_dir.mkdir(parents=True, exist_ok=True)
    ticker_dir.mkdir(parents=True, exist_ok=True)
    history_path = history_dir / f"{payload['generated_at'][:10]}_news.json"
    _write_json(history_path, payload)
    paths["news_history_snapshot"] = history_path
    _write_ticker_outputs(ticker_dir, payload.get("news_items", []), payload.get("catalysts", []), paths)
    path_strings = {key: str(path) for key, path in paths.items()}
    payload["summary"]["output_paths"] = path_strings
    _write_json(paths["latest_news_summary_json"], payload["summary"])
    markdown = render_news_markdown(payload)
    if contains_banned_language(markdown):
        raise ValueError("news report contains blocked language outside the required disclaimer")
    paths["latest_news_report_md"].write_text(markdown, encoding="utf-8")
    report_json = config.get("input_files", {}).get("latest_report_json")
    if report_json:
        append_news_summary_to_report(report_json, payload["summary"], str(paths["latest_news_report_md"]))
    return path_strings


def build_summary(
    generated_at: str,
    config: dict[str, Any],
    tickers: list[str],
    news_items: list[dict[str, Any]],
    catalysts: list[dict[str, Any]],
    provider_status: dict[str, Any],
    warnings: list[str],
    errors: list[str],
) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for catalyst in catalysts:
        category = catalyst.get("category", "unknown")
        counts[category] = counts.get(category, 0) + 1
    tickers_with_news = {item.get("ticker") for item in news_items if item.get("ticker")}
    return {
        "generated_at": generated_at,
        "news_system_name": config.get("news_system_name", "alphahunter_m14_news_catalyst_lite"),
        "tickers_requested": len(tickers),
        "tickers_with_news": len(tickers_with_news),
        "total_news_items": len(news_items),
        "unique_news_items": len(news_items),
        "catalyst_count": len(catalysts),
        "positive_catalyst_count": sum(1 for item in catalysts if item.get("sentiment_label") == "positive"),
        "risk_catalyst_count": sum(1 for item in catalysts if item.get("risk_score_impact", 0) < 0 or item.get("sentiment_label") == "negative"),
        "manual_review_count": sum(1 for item in catalysts if item.get("manual_review_required")),
        "catalyst_counts_by_category": counts,
        "provider_status": provider_status,
        "provider_failure_count": provider_status.get("provider_failure_count", len(provider_status.get("failures", []))),
        "warnings": warnings,
        "errors": errors,
        "output_paths": {},
    }


def render_news_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    catalysts = payload.get("catalysts", [])
    news_items = payload.get("news_items", [])
    lines = [
        "# AlphaHunter News and Catalyst Lite",
        "",
        "## News and Catalyst Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Tickers requested: {summary.get('tickers_requested', 0)}",
        f"- Tickers with news: {summary.get('tickers_with_news', 0)}",
        f"- Unique news items: {summary.get('unique_news_items', 0)}",
        f"- Catalysts detected: {summary.get('catalyst_count', 0)}",
        f"- Potential positive catalysts: {summary.get('positive_catalyst_count', 0)}",
        f"- Potential risk catalysts: {summary.get('risk_catalyst_count', 0)}",
        f"- Manual review items: {summary.get('manual_review_count', 0)}",
        "",
        "## Provider Status",
        "",
        f"- Providers attempted: {', '.join(summary.get('provider_status', {}).get('providers_attempted', [])) or 'none'}",
        f"- Providers used: {', '.join(summary.get('provider_status', {}).get('providers_used', [])) or 'none'}",
        f"- Provider failures: {summary.get('provider_failure_count', 0)}",
        "",
        "## Top Positive Catalysts",
        "",
        *_catalyst_lines([item for item in catalysts if item.get("sentiment_label") == "positive"]),
        "",
        "## Top Risk Catalysts",
        "",
        *_catalyst_lines([item for item in catalysts if item.get("risk_score_impact", 0) < 0 or item.get("sentiment_label") == "negative"]),
        "",
        "## Manual Review Required",
        "",
        *_catalyst_lines([item for item in catalysts if item.get("manual_review_required")]),
        "",
        "## Candidate News by Ticker",
        "",
        *_ticker_lines(news_items),
        "",
        "## Catalyst Categories",
        "",
        *[f"- {category}: {count}" for category, count in sorted(summary.get("catalyst_counts_by_category", {}).items())],
        "",
        "## Missing News/Data Issues",
        "",
        *_warning_lines(summary.get("warnings", []), summary.get("errors", [])),
        "",
        "## Links / Source URLs",
        "",
        *_source_lines(news_items),
        "",
        "## Disclaimer",
        "",
        NEWS_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def append_news_summary_to_report(report_json_path: str | Path, summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path(report_json_path)
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["news_summary"] = summary
        payload["news_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = json_path.with_suffix(".md")
    if not markdown_path.exists():
        return
    text = markdown_path.read_text(encoding="utf-8")
    if "## News & Catalysts" in text:
        return
    section = "\n".join([
        "## News & Catalysts",
        "",
        f"- Tickers checked: {summary.get('tickers_requested', 0)}",
        f"- Tickers with recent news: {summary.get('tickers_with_news', 0)}",
        f"- Catalysts detected: {summary.get('catalyst_count', 0)}",
        f"- Potential positive catalysts: {summary.get('positive_catalyst_count', 0)}",
        f"- Potential risk catalysts: {summary.get('risk_catalyst_count', 0)}",
        f"- Manual news review items: {summary.get('manual_review_count', 0)}",
        f"- Full news report: {report_path}",
        "",
    ])
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    markdown_path.write_text(text, encoding="utf-8")


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(NEWS_DISCLAIMER, "").lower()
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def safe_output_text(value: Any) -> str:
    text = str(value or "")
    replacements = {
        r"\bbuy\b": "positive rating action",
        r"\bsell\b": "negative rating action",
        r"strong\s+buy": "positive rating action",
        r"strong\s+sell": "negative rating action",
    }
    for pattern, replacement in replacements.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_ticker_outputs(ticker_dir: Path, news_items: list[dict[str, Any]], catalysts: list[dict[str, Any]], paths: dict[str, Path]) -> None:
    by_ticker: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for item in news_items:
        by_ticker.setdefault(item.get("ticker", "UNKNOWN"), {"news_items": [], "catalysts": []})["news_items"].append(item)
    for item in catalysts:
        by_ticker.setdefault(item.get("ticker", "UNKNOWN"), {"news_items": [], "catalysts": []})["catalysts"].append(item)
    for ticker, payload in by_ticker.items():
        path = ticker_dir / f"{ticker}_news.json"
        _write_json(path, payload)
        paths[f"ticker_{ticker}_news"] = path


def _catalyst_lines(catalysts: list[dict[str, Any]]) -> list[str]:
    if not catalysts:
        return ["- No catalysts in this section."]
    sorted_items = sorted(catalysts, key=lambda item: (item.get("materiality_score", 0), abs(item.get("catalyst_score_impact", 0)) + abs(item.get("risk_score_impact", 0))), reverse=True)
    return [
        f"- {item.get('ticker')}: {item.get('category')} ({item.get('sentiment_label')}), relevance {item.get('relevance_score')}, materiality {item.get('materiality_score')} - {safe_output_text(item.get('title'))}"
        for item in sorted_items[:10]
    ]


def _ticker_lines(news_items: list[dict[str, Any]]) -> list[str]:
    if not news_items:
        return ["- No recent news items captured."]
    counts: dict[str, int] = {}
    for item in news_items:
        counts[item.get("ticker", "UNKNOWN")] = counts.get(item.get("ticker", "UNKNOWN"), 0) + 1
    return [f"- {ticker}: {count} unique news items" for ticker, count in sorted(counts.items())]


def _warning_lines(warnings: list[str], errors: list[str]) -> list[str]:
    lines = [f"- Warning: {safe_output_text(item)}" for item in warnings[:10]]
    lines.extend(f"- Error: {safe_output_text(item)}" for item in errors[:10])
    return lines or ["- No news data issues recorded."]


def _source_lines(news_items: list[dict[str, Any]]) -> list[str]:
    rows = [item for item in news_items if item.get("url")]
    if not rows:
        return ["- No source URLs were available."]
    return [f"- {item.get('ticker')}: {safe_output_text(item.get('title'))} - {item.get('url')}" for item in rows[:15]]
