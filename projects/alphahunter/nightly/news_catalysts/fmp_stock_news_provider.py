"""FMP stable stock-news provider adapter."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.nightly.providers.fmp_client import FMPClient

from .news_types import NewsCatalystEvent, utc_now


class FMPStockNewsProvider:
    provider_name = "fmp"

    def __init__(self, provider_config: dict[str, Any] | None = None) -> None:
        self.client = FMPClient(provider_config or {})

    @property
    def available(self) -> bool:
        return self.client.is_available

    def fetch(self, ticker: str, *, limit: int = 10) -> tuple[list[NewsCatalystEvent], dict[str, Any]]:
        response = self.client.get_stock_news(ticker, limit=limit)
        diagnostics = {
            "provider": self.provider_name,
            "ticker": ticker.upper(),
            "success": response.success,
            "provider_status": _provider_status(response),
            "status_code": response.status_code,
            "error_type": response.error_type,
            "error_message": response.error_message_sanitized,
            "endpoint": response.endpoint,
            "endpoint_name": response.endpoint_name,
            "cache_hit": response.cache_hit,
        }
        if not response.success:
            return [], diagnostics
        events = normalize_fmp_stock_news(response.data, ticker)
        diagnostics["event_count"] = len(events)
        if not events:
            diagnostics["provider_status"] = "no_results"
        return events, diagnostics


def normalize_fmp_stock_news(data: Any, ticker: str) -> list[NewsCatalystEvent]:
    rows = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
    output: list[NewsCatalystEvent] = []
    ticker = ticker.upper()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        symbols = _symbols(row)
        if symbols and ticker not in symbols:
            continue
        headline = str(row.get("title") or row.get("headline") or row.get("site") or "").strip()
        if not headline:
            continue
        output.append(
            NewsCatalystEvent(
                ticker=ticker,
                headline=headline,
                summary=str(row.get("text") or row.get("summary") or "").strip(),
                source=str(row.get("site") or row.get("publisher") or "FMP").strip(),
                source_url=str(row.get("url") or row.get("link") or "").strip(),
                published_at=str(row.get("publishedDate") or row.get("date") or row.get("published_at") or "").strip() or None,
                fetched_at=utc_now(),
                provider="fmp",
                raw_event_id=str(row.get("id") or row.get("uuid") or f"fmp-{ticker}-{index}"),
                symbols=symbols or [ticker],
            )
        )
    return output


def _symbols(row: dict[str, Any]) -> list[str]:
    raw = row.get("symbol") or row.get("symbols") or row.get("tickers")
    if isinstance(raw, str):
        values = [item.strip().upper() for item in raw.replace(";", ",").split(",")]
    elif isinstance(raw, list):
        values = [str(item).strip().upper() for item in raw]
    else:
        values = []
    return [value for value in values if value]


def _provider_status(response: Any) -> str:
    if response.success:
        return "succeeded"
    error_type = str(getattr(response, "error_type", "") or "").lower()
    message = str(getattr(response, "error_message_sanitized", "") or "").lower()
    if error_type in {"missing_api_key"}:
        return "not_configured"
    if error_type in {"rate_limited", "budget_exhausted"}:
        return "rate_limited"
    if error_type in {"unauthorized"}:
        return "unauthorized"
    if error_type in {"timeout"}:
        return "timeout"
    if error_type in {"empty_response"}:
        return "no_results"
    restricted_markers = ("restricted", "subscription", "premium", "not available", "current plan", "paid", "upgrade")
    if error_type in {"legacy_endpoint"} or any(marker in message for marker in restricted_markers):
        return "restricted"
    return "failed"
