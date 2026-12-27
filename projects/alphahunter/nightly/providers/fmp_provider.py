"""Financial Modeling Prep provider for AlphaHunter nightly scanner."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .base import NightlyDataProvider
from .env_loader import get_env
from .fmp_client import FMPClient
from .fmp_mapper import map_fmp_payload
from .provider_types import ProviderResult


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class FMPProvider(NightlyDataProvider):
    provider_name = "fmp"

    def __init__(self, config: dict, provider_config: dict) -> None:
        super().__init__(config, provider_config)
        client_config = dict(provider_config)
        client_config.update(config)
        self.client = FMPClient(client_config)

    @property
    def api_key(self) -> str | None:
        env_name = self.config.get("api_key_env", "ALPHAHUNTER_FMP_API_KEY")
        value = get_env(env_name)
        self.client.api_key = value
        return value

    @property
    def is_available(self) -> bool:
        self.client.api_key = self.api_key
        return self.client.is_available

    def get_company_profile(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_quote(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        return self.get_all_data(ticker, period)

    def get_fundamentals(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        fetched_at = utc_now()
        if not self.is_available:
            return ProviderResult(False, self.provider_name, ticker, errors=["missing API key"], fetched_at=fetched_at)
        try:
            self._last_warnings: list[str] = []
            payload = {
                "profile": self._fetch_optional("profile", {"symbol": ticker}, ticker=ticker),
                "quote": self._fetch_optional("quote", {"symbol": ticker}, ticker=ticker),
                "historical_prices": self._fetch_optional("historical_price_eod_full", {"symbol": ticker}, ticker=ticker),
                "income_statement": self._fetch_optional("income_statement", {"symbol": ticker, "period": "quarter", "limit": "8"}, ticker=ticker),
                "cash_flow_statement": self._fetch_optional("cash_flow_statement", {"symbol": ticker, "period": "quarter", "limit": "8"}, ticker=ticker),
                "balance_sheet": self._fetch_optional("balance_sheet_statement", {"symbol": ticker, "period": "quarter", "limit": "8"}, ticker=ticker),
                "key_metrics": self._skip_unconfirmed_endpoint("key_metrics"),
                "ratios": self._fetch_optional("ratios", {"symbol": ticker, "period": "quarter", "limit": "8"}, ticker=ticker),
                "earnings_calendar": self._skip_unconfirmed_endpoint("earnings"),
                "stock_news": self._skip_unconfirmed_endpoint("news"),
            }
            if not any(payload.values()):
                return ProviderResult(False, self.provider_name, ticker, errors=self._last_warnings or ["empty provider response"], fetched_at=fetched_at)
            data = map_fmp_payload(ticker, payload, fetched_at)
            warnings = [f"missing_fmp_field:{field}" for field in data.missing_fields]
            warnings.extend(self._last_warnings)
            data.warnings.extend(warnings)
            return ProviderResult(True, self.provider_name, ticker, data=data, warnings=warnings, fetched_at=fetched_at, raw_payload_available=True)
        except Exception as exc:
            return ProviderResult(False, self.provider_name, ticker, errors=[f"{type(exc).__name__}: {_sanitize(str(exc), self.api_key)}"], fetched_at=fetched_at)

    def _fetch_optional(self, endpoint_name: str, params: dict[str, Any] | None = None, *, ticker: str = "") -> Any:
        try:
            return self._get_json(endpoint_name, params, ticker=ticker)
        except Exception as exc:
            if not hasattr(self, "_last_warnings"):
                self._last_warnings = []
            self._last_warnings.append(f"fmp_endpoint_unavailable:{_data_type_for_endpoint(endpoint_name)}:{_sanitize(str(exc), self.api_key)}")
            return []

    def _get_json(self, endpoint_name: str, params: dict[str, Any] | None = None, *, ticker: str = "") -> Any:
        response = self.client.request_json(endpoint_name, params, data_type=_data_type_for_endpoint(endpoint_name), ticker=ticker or str((params or {}).get("symbol") or ""))
        if not response.success:
            raise RuntimeError(response.error_message_sanitized or response.error_type or "provider request failed")
        return response.data

    def _skip_unconfirmed_endpoint(self, data_type: str) -> list[Any]:
        if not hasattr(self, "_last_warnings"):
            self._last_warnings = []
        self._last_warnings.append(f"fmp_endpoint_unavailable:{data_type}:stable endpoint not configured")
        return []


def _data_type_for_endpoint(endpoint: str) -> str:
    if endpoint == "profile" or "/profile/" in endpoint:
        return "profile"
    if endpoint == "quote" or "/quote/" in endpoint:
        return "quote"
    if endpoint == "historical_price_eod_full" or "/historical-price-full/" in endpoint:
        return "prices_1y"
    if endpoint == "income_statement" or "/income-statement/" in endpoint:
        return "income"
    if endpoint == "cash_flow_statement" or "/cash-flow-statement/" in endpoint:
        return "cash_flow"
    if endpoint == "balance_sheet_statement" or "/balance-sheet-statement/" in endpoint:
        return "balance"
    if endpoint == "key_metrics" or "/key-metrics/" in endpoint:
        return "key_metrics"
    if endpoint == "ratios" or "/ratios/" in endpoint:
        return "ratios"
    if endpoint in {"earnings", "earnings_calendar"} or "/earning_calendar/" in endpoint:
        return "earnings"
    if endpoint in {"news", "stock_news"} or endpoint == "/stock_news":
        return "news"
    return "generic"


def _ticker_from_endpoint(endpoint: str) -> str:
    parts = [part for part in endpoint.split("/") if part]
    if not parts or endpoint == "/stock_news":
        return ""
    return parts[-1]


def _sanitize(message: str, api_key: str | None) -> str:
    sanitized = message
    if api_key:
        sanitized = sanitized.replace(api_key, "[REDACTED]")
    return sanitized.replace("apikey=", "apikey=[REDACTED]")
