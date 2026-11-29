"""Alpha Vantage News & Sentiment provider adapter."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from projects.alphahunter.nightly.providers.env_loader import get_env

from .news_types import NewsCatalystEvent, utc_now


class AlphaVantageNewsProvider:
    provider_name = "alpha_vantage"
    base_url = "https://www.alphavantage.co/query"

    def __init__(self, provider_config: dict[str, Any] | None = None) -> None:
        provider_config = provider_config or {}
        self.api_key = (
            get_env("QAVOREL_ALPHAVANTAGE_API_KEY")
            or get_env("ALPHAVANTAGE_API_KEY")
            or get_env("ALPHAHUNTER_ALPHAVANTAGE_API_KEY")
            or str(provider_config.get("alpha_vantage_api_key") or "")
        )
        runtime = provider_config.get("provider_runtime", {}) if isinstance(provider_config.get("provider_runtime"), dict) else {}
        self.timeout = int(runtime.get("request_timeout_seconds", 15))

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def fetch(self, ticker: str, *, limit: int = 10) -> tuple[list[NewsCatalystEvent], dict[str, Any]]:
        ticker = ticker.upper().strip()
        params = {
            "function": "NEWS_SENTIMENT",
            "tickers": ticker,
            "limit": str(limit),
            "sort": "LATEST",
            "apikey": self.api_key,
        }
        safe_url = self.base_url + "?" + urllib.parse.urlencode({**params, "apikey": "[REDACTED]"})
        diagnostics = {"provider": self.provider_name, "ticker": ticker, "endpoint": safe_url}
        if not self.api_key:
            diagnostics.update({"success": False, "provider_status": "not_configured", "error_type": "missing_api_key"})
            return [], diagnostics
        try:
            with urllib.request.urlopen(self.base_url + "?" + urllib.parse.urlencode(params), timeout=self.timeout) as response:
                status_code = getattr(response, "status", None) or getattr(response, "code", None)
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            diagnostics.update(
                {
                    "success": False,
                    "provider_status": "timeout" if "timed out" in str(exc).lower() else "failed",
                    "error_type": type(exc).__name__,
                    "error_message": str(exc).replace(self.api_key, "[REDACTED]"),
                }
            )
            return [], diagnostics
        provider_status = _status_from_payload(data)
        diagnostics.update({"success": provider_status in {"succeeded", "no_results"}, "provider_status": provider_status, "status_code": status_code})
        if provider_status not in {"succeeded", "no_results"}:
            diagnostics["error_message"] = _safe_message(data, self.api_key)
            return [], diagnostics
        events = normalize_alpha_vantage_news(data, ticker, limit=limit)
        if not events:
            diagnostics["provider_status"] = "no_results"
        diagnostics["event_count"] = len(events)
        return events, diagnostics


def normalize_alpha_vantage_news(data: Any, ticker: str, *, limit: int = 10) -> list[NewsCatalystEvent]:
    rows = data.get("feed", []) if isinstance(data, dict) else []
    ticker = ticker.upper()
    output: list[NewsCatalystEvent] = []
    for index, row in enumerate(rows[:limit]):
        if not isinstance(row, dict):
            continue
        if not _mentions_ticker(row, ticker):
            continue
        headline = str(row.get("title") or "").strip()
        if not headline:
            continue
        output.append(
            NewsCatalystEvent(
                ticker=ticker,
                headline=headline,
                summary=str(row.get("summary") or "").strip(),
                source=str(row.get("source") or "Alpha Vantage").strip(),
                source_url=str(row.get("url") or "").strip(),
                published_at=_published_at(row.get("time_published")),
                fetched_at=utc_now(),
                provider="alpha_vantage",
                sentiment_label=_sentiment(row, ticker),
                raw_event_id=str(row.get("url") or f"alpha-vantage-{ticker}-{index}"),
                symbols=_symbols(row) or [ticker],
            )
        )
    return output


def _status_from_payload(data: Any) -> str:
    if not isinstance(data, dict):
        return "failed"
    text = " ".join(str(data.get(key) or "") for key in ("Error Message", "Information", "Note", "message")).lower()
    if "invalid api call" in text or "invalid api key" in text:
        return "unauthorized"
    if "rate limit" in text or "standard api call frequency" in text or "thank you for using alpha vantage" in text:
        return "rate_limited"
    if "premium" in text or "subscription" in text or "restricted" in text:
        return "restricted"
    feed = data.get("feed")
    if isinstance(feed, list):
        return "succeeded" if feed else "no_results"
    return "failed"


def _safe_message(data: Any, api_key: str | None) -> str:
    if not isinstance(data, dict):
        return ""
    text = " ".join(str(data.get(key) or "") for key in ("Error Message", "Information", "Note", "message"))
    return text.replace(api_key or "", "[REDACTED]")


def _mentions_ticker(row: dict[str, Any], ticker: str) -> bool:
    symbols = _symbols(row)
    return not symbols or ticker in symbols


def _symbols(row: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for item in row.get("ticker_sentiment", []) if isinstance(row.get("ticker_sentiment"), list) else []:
        if isinstance(item, dict) and item.get("ticker"):
            values.append(str(item["ticker"]).upper().strip())
    return [value for value in values if value]


def _sentiment(row: dict[str, Any], ticker: str) -> str:
    for item in row.get("ticker_sentiment", []) if isinstance(row.get("ticker_sentiment"), list) else []:
        if not isinstance(item, dict) or str(item.get("ticker") or "").upper() != ticker:
            continue
        label = str(item.get("ticker_sentiment_label") or item.get("sentiment_label") or "").lower()
        if "bullish" in label:
            return "positive"
        if "bearish" in label:
            return "negative"
        if label:
            return "neutral"
    return "uncertain"


def _published_at(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y%m%dT%H%M%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc, microsecond=0).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    return text
