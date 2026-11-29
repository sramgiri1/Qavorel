"""Normalize provider-specific news payloads into AlphaHunter news items."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from .news_types import NormalizedNewsItem


def normalize_news_items(
    ticker: str,
    items: list[dict[str, Any]],
    *,
    source_provider: str,
    source_endpoint: str,
    fetched_at: str,
    now: datetime | None = None,
) -> list[NormalizedNewsItem]:
    normalized: list[NormalizedNewsItem] = []
    for item in items:
        news = normalize_news_item(ticker, item, source_provider=source_provider, source_endpoint=source_endpoint, fetched_at=fetched_at, now=now)
        if news and news.title:
            normalized.append(news)
    return normalized


def normalize_news_item(
    ticker: str,
    item: dict[str, Any],
    *,
    source_provider: str,
    source_endpoint: str,
    fetched_at: str,
    now: datetime | None = None,
) -> NormalizedNewsItem | None:
    title = _clean_text(item.get("title") or item.get("headline") or item.get("name"))
    summary = _clean_text(item.get("text") or item.get("summary") or item.get("description") or "")
    if not title and not summary:
        return None
    publisher = _clean_text(item.get("site") or item.get("publisher") or item.get("source") or "")
    published_at = _published_at(item)
    url = str(item.get("url") or item.get("link") or "").strip()
    symbols = _symbols(item)
    normalized_symbols = sorted({str(symbol).upper().strip() for symbol in symbols if str(symbol).strip()})
    ticker = ticker.upper().strip()
    if ticker and ticker not in normalized_symbols:
        normalized_symbols.append(ticker)
    warnings = []
    if not url:
        warnings.append("missing_url")
    if not published_at:
        warnings.append("missing_published_at")
    age_days = _age_days(published_at, now=now)
    news_id = _news_id(ticker, title, published_at, url)
    return NormalizedNewsItem(
        news_id=news_id,
        ticker=ticker,
        title=title,
        summary=summary,
        publisher=publisher,
        published_at=published_at,
        url=url,
        source_provider=source_provider,
        source_endpoint=source_endpoint,
        fetched_at=fetched_at,
        raw_symbols=[str(symbol) for symbol in symbols],
        normalized_symbols=normalized_symbols,
        age_days=age_days,
        warnings=warnings,
    )


def _published_at(item: dict[str, Any]) -> str | None:
    raw = item.get("publishedDate") or item.get("published_at") or item.get("datetime") or item.get("date")
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(float(raw), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    text = str(raw).strip()
    if not text:
        return None
    if "T" not in text and len(text) == 10:
        return f"{text}T00:00:00Z"
    if text.endswith("Z"):
        return text
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except ValueError:
        return text


def _age_days(published_at: str | None, now: datetime | None = None) -> float | None:
    if not published_at:
        return None
    now = now or datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0.0, round((now - parsed.astimezone(timezone.utc)).total_seconds() / 86400, 3))
    except ValueError:
        return None


def _symbols(item: dict[str, Any]) -> list[Any]:
    for key in ("symbol", "symbols", "tickers", "relatedTickers"):
        value = item.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
    return []


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").replace("\n", " ").split())


def _news_id(ticker: str, title: str, published_at: str | None, url: str) -> str:
    key = "|".join([ticker.upper(), title.lower(), published_at or "", url])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

