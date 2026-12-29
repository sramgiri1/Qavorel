"""Finnhub /quote client for local paper trading.

Finnhub /quote returns c, d, dp, h, l, o, pc, t and no bid/ask. The API key is
never written to logs, URLs stored in artifacts, or exception text.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

from projects.alphahunter.nightly.news_catalysts.finnhub_company_news_provider import resolve_finnhub_api_key
from projects.alphahunter.trading.finnhub_http import FinnhubHTTPError, finnhub_get_json, http_status_from_exception
from projects.alphahunter.trading.quote_freshness import classify_quote_freshness, parse_quote_timestamp

FINNHUB_QUOTE_URL = "https://finnhub.io/api/v1/quote"
# Live Finnhub quotes during market hours were observed about 15 seconds old.
# 60 seconds allows a few update cycles while still rejecting last-session prints.
DEFAULT_FINNHUB_MAX_QUOTE_AGE_SECONDS = 60.0

UrlOpener = Callable[..., Any]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fetch_finnhub_quote(
    ticker: str,
    *,
    api_key: str | None = None,
    timeout_seconds: int = 10,
    opener: UrlOpener | None = None,
    now: datetime | None = None,
    max_age_seconds: float = DEFAULT_FINNHUB_MAX_QUOTE_AGE_SECONDS,
) -> dict[str, Any]:
    symbol = str(ticker or "").upper().strip()
    fetched_at = utc_now_iso()
    key = api_key if api_key is not None else resolve_finnhub_api_key()
    payload: dict[str, Any] = {
        "ticker": symbol,
        "provider": "finnhub",
        "endpoint": FINNHUB_QUOTE_URL,
        "fetched_at": fetched_at,
        "ok": False,
        "last_price": None,
        "quote_timestamp": None,
        "blockers": [],
    }
    if not symbol:
        payload["blockers"] = ["missing_ticker"]
        return payload
    if not key:
        payload["blockers"] = ["missing_finnhub_api_key"]
        return payload
    query = urllib.parse.urlencode({"symbol": symbol, "token": key})
    url = f"{FINNHUB_QUOTE_URL}?{query}"
    try:
        raw = finnhub_get_json(url, timeout_seconds=timeout_seconds, opener=opener)
    except Exception as exc:
        status = http_status_from_exception(exc)
        reason = f"finnhub_quote_failed:{type(exc).__name__}"
        if isinstance(exc, FinnhubHTTPError) or status is not None:
            reason = f"finnhub_quote_failed:HTTPError:{status or 'unknown'}"
        payload["blockers"] = [reason]
        payload["http_status"] = status
        payload["error"] = _sanitize(f"{type(exc).__name__}: {exc}", key)
        return payload
    if not isinstance(raw, dict):
        payload["blockers"] = ["finnhub_quote_invalid"]
        return payload
    last_price = _number(raw.get("c"))
    stamp = parse_quote_timestamp(raw.get("t"))
    payload.update(
        {
            "raw_fields": {field: raw.get(field) for field in ("c", "d", "dp", "h", "l", "o", "pc", "t")},
            "last_price": last_price,
            "previous_close": _number(raw.get("pc")),
            "open": _number(raw.get("o")),
            "high": _number(raw.get("h")),
            "low": _number(raw.get("l")),
            "quote_timestamp": stamp.isoformat().replace("+00:00", "Z") if stamp else None,
            "quote_unix": raw.get("t"),
        }
    )
    payload["blockers"] = quote_blockers(payload, now=now, max_age_seconds=max_age_seconds)
    payload["ok"] = not payload["blockers"]
    freshness = classify_quote_freshness(
        quote_timestamp=payload.get("quote_timestamp"),
        fetched_at=None,
        realtime_status="finnhub",
        provider="finnhub",
        max_age_seconds=max_age_seconds,
        now=now,
    )
    payload.update(freshness)
    return payload


def fetch_finnhub_quotes(
    tickers: list[str],
    **kwargs: Any,
) -> dict[str, dict[str, Any]]:
    snapshots: dict[str, dict[str, Any]] = {}
    for ticker in tickers:
        symbol = str(ticker or "").upper().strip()
        if not symbol or symbol in snapshots:
            continue
        snapshots[symbol] = fetch_finnhub_quote(symbol, **kwargs)
    return snapshots


def quote_blockers(
    quote: dict[str, Any],
    *,
    now: datetime | None = None,
    max_age_seconds: float = DEFAULT_FINNHUB_MAX_QUOTE_AGE_SECONDS,
) -> list[str]:
    blockers: list[str] = []
    price = _number(quote.get("last_price") if quote.get("last_price") is not None else quote.get("c"))
    if price is None:
        blockers.append("missing_quote")
    elif price <= 0:
        blockers.append("zero_or_negative_quote")
    stamp = quote.get("quote_timestamp") if quote.get("quote_timestamp") not in {None, ""} else quote.get("t")
    if parse_quote_timestamp(stamp) is None:
        blockers.append("quote_timestamp_missing")
        return blockers
    freshness = classify_quote_freshness(
        quote_timestamp=stamp,
        fetched_at=None,
        realtime_status="finnhub",
        provider="finnhub",
        max_age_seconds=max_age_seconds,
        now=now,
    )
    if freshness["quote_age_seconds"] is None:
        blockers.append("quote_timestamp_missing")
    elif freshness["quote_is_stale"]:
        blockers.append("stale_quote")
    return blockers


def _sanitize(text: str, api_key: str | None) -> str:
    cleaned = str(text or "")
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    return cleaned.replace("token=", "token=[REDACTED]")


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number
