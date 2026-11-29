"""Polygon provider stub for future AlphaHunter hardening."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from .base import NightlyDataProvider
from .provider_types import ProviderResult


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class PolygonProvider(NightlyDataProvider):
    provider_name = "polygon"

    @property
    def api_key(self) -> str | None:
        env_name = self.config.get("api_key_env", "ALPHAHUNTER_POLYGON_API_KEY")
        return os.environ.get(env_name)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def get_company_profile(self, ticker: str) -> ProviderResult:
        return self._not_implemented(ticker, "company_profile")

    def get_quote(self, ticker: str) -> ProviderResult:
        return self._not_implemented(ticker, "quote")

    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        return self._not_implemented(ticker, "price_history")

    def get_fundamentals(self, ticker: str) -> ProviderResult:
        return self._not_implemented(ticker, "fundamentals")

    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        return self._not_implemented(ticker, "all_data")

    def _not_implemented(self, ticker: str, stage: str) -> ProviderResult:
        return ProviderResult(False, self.provider_name, ticker, errors=[f"{stage} not implemented in M3"], fetched_at=utc_now())

