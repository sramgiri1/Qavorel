"""Nightly provider wrapper for E*TRADE quote snapshots."""

from __future__ import annotations

from datetime import datetime, timezone

from projects.alphahunter.providers.etrade_market_data_provider import ETradeMarketDataProvider

from .base import NightlyDataProvider
from .provider_types import ProviderResult


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ETradeQuoteProvider(NightlyDataProvider):
    provider_name = "etrade"

    def __init__(self, config: dict, provider_config: dict) -> None:
        super().__init__(config, provider_config)
        merged = dict(provider_config)
        merged["etrade_market_data"] = {**(provider_config.get("etrade_market_data") or {}), **config}
        self.adapter = ETradeMarketDataProvider(merged)

    @property
    def is_available(self) -> bool:
        if not bool(self.config.get("enabled", True)):
            return False
        try:
            return bool(self.adapter.is_available)
        except Exception:
            return False

    def get_company_profile(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_quote(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        return ProviderResult(False, self.provider_name, ticker, errors=["E*TRADE quote provider does not provide historical OHLCV"], fetched_at=utc_now())

    def get_fundamentals(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        fetched_at = utc_now()
        if not self.is_available:
            return ProviderResult(False, self.provider_name, ticker, errors=["E*TRADE quote provider unavailable"], fetched_at=fetched_at)
        try:
            data = self.adapter.get_ticker_data(ticker, provider_mode=str(self.provider_config.get("provider_mode") or "live"))
            if not data:
                return ProviderResult(False, self.provider_name, ticker, errors=["empty E*TRADE quote response"], fetched_at=fetched_at)
            return ProviderResult(True, self.provider_name, ticker, data=data, warnings=data.warnings, fetched_at=fetched_at, raw_payload_available=True)
        except Exception as exc:
            return ProviderResult(False, self.provider_name, ticker, errors=[f"{type(exc).__name__}: {exc}"], fetched_at=fetched_at)

