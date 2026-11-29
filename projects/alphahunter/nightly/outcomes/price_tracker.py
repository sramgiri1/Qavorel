"""Price lookup helpers for outcome tracking."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..data_fetcher import ProviderRouterDataFetcher
from .outcome_types import PricePoint


class PriceTracker:
    def __init__(
        self,
        provider_config_file: str | None = None,
        price_data: dict[str, list[dict[str, Any]]] | None = None,
        fetcher: Any | None = None,
        allow_fetch: bool = True,
        provider_mode: str | None = "cache-only",
        request_timeout_seconds: int | None = None,
        max_fmp_calls: int | None = 0,
        heartbeat_path: str | None = None,
    ) -> None:
        self.provider_config_file = provider_config_file
        self.price_data = price_data or {}
        self.fetcher = fetcher
        self.allow_fetch = allow_fetch
        self.provider_mode = provider_mode or "cache-only"
        self.request_timeout_seconds = request_timeout_seconds
        self.max_fmp_calls = max_fmp_calls
        self.heartbeat_path = heartbeat_path
        self.warnings: list[str] = []

    def get_price_series(self, ticker: str, period: str = "1y") -> list[PricePoint]:
        rows = self.price_data.get(ticker)
        if rows is None:
            if not self.allow_fetch:
                self.warnings.append(f"{ticker}: price data unavailable")
                return []
            rows = self._fetch_rows(ticker, period)
        points: list[PricePoint] = []
        for row in rows or []:
            price = row.get("adjusted_close")
            if not isinstance(price, (int, float)):
                price = row.get("close")
            if isinstance(price, (int, float)) and row.get("date"):
                points.append(PricePoint(date=str(row["date"]), price=float(price), provider=row.get("provider", "provider_router")))
        return sorted(points, key=lambda item: item.date)

    def latest_available_close(self, ticker: str) -> PricePoint | None:
        series = self.get_price_series(ticker)
        return series[-1] if series else None

    def price_on_or_after_trading_index(self, series: list[PricePoint], selection_price_date: str, trading_days: int) -> PricePoint | None:
        future = [point for point in series if point.date > selection_price_date]
        if len(future) < trading_days:
            return None
        return future[trading_days - 1]

    def _fetch_rows(self, ticker: str, period: str) -> list[dict[str, Any]]:
        try:
            fetcher = self.fetcher or ProviderRouterDataFetcher(
                self.provider_config_file,
                provider_mode=self.provider_mode,
                request_timeout_seconds=self.request_timeout_seconds,
                max_fmp_calls=self.max_fmp_calls,
                heartbeat_path=self.heartbeat_path,
            )
            data = fetcher.fetch(ticker, period)
            return list(data.price_history)
        except Exception as exc:
            self.warnings.append(f"{ticker}: price fetch failed: {type(exc).__name__}: {exc}")
            return []


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
