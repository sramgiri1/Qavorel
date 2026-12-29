"""Finnhub provider for AlphaHunter nightly M3."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .base import NightlyDataProvider
from .env_loader import get_env
from .provider_types import ProviderField, ProviderResult, TickerData


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class FinnhubProvider(NightlyDataProvider):
    provider_name = "finnhub"
    base_url = "https://finnhub.io/api/v1"

    @property
    def api_key(self) -> str | None:
        env_name = self.config.get("api_key_env", "ALPHAHUNTER_FINNHUB_API_KEY")
        return get_env(env_name)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def get_company_profile(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_quote(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        return ProviderResult(False, self.provider_name, ticker, errors=["historical price endpoint not used in M3"], fetched_at=utc_now())

    def get_fundamentals(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        fetched_at = utc_now()
        if not self.is_available:
            return ProviderResult(False, self.provider_name, ticker, errors=["missing API key"], fetched_at=fetched_at)
        try:
            profile = self._get_json("/stock/profile2", {"symbol": ticker})
            quote = self._get_json("/quote", {"symbol": ticker})
            metrics = self._get_json("/stock/metric", {"symbol": ticker, "metric": "all"})
            data = _normalize_finnhub(ticker, profile, quote, metrics, fetched_at)
            return ProviderResult(True, self.provider_name, ticker, data=data, fetched_at=fetched_at, raw_payload_available=True)
        except Exception as exc:
            return ProviderResult(False, self.provider_name, ticker, errors=[f"{type(exc).__name__}: {_sanitize(str(exc))}"], fetched_at=fetched_at)

    def _get_json(self, endpoint: str, params: dict[str, str]) -> Any:
        from projects.alphahunter.trading.finnhub_http import finnhub_get_json

        params = dict(params)
        params["token"] = self.api_key or ""
        url = f"{self.base_url}{endpoint}?{urllib.parse.urlencode(params)}"
        return finnhub_get_json(url, timeout_seconds=int(self.provider_config.get("timeouts", {}).get("per_request_seconds", 20)))


def _normalize_finnhub(ticker: str, profile: dict[str, Any], quote: dict[str, Any], metrics: dict[str, Any], fetched_at: str) -> TickerData:
    metric = metrics.get("metric", {}) if isinstance(metrics, dict) else {}
    data = TickerData(
        ticker=ticker,
        company_name=profile.get("name") or ticker,
        sector=profile.get("finnhubIndustry"),
        industry=profile.get("finnhubIndustry"),
        description=profile.get("name"),
        latest_price=_number(quote.get("c")),
        market_cap=_market_cap(profile.get("marketCapitalization")),
        shares_outstanding=_number(profile.get("shareOutstanding")),
        average_volume=_number(metric.get("10DayAverageTradingVolume")),
        price_history=[],
        revenue_growth=_number(metric.get("revenueGrowthTTMYoy")),
        earnings_growth=_number(metric.get("epsGrowthTTMYoy")),
        gross_margin=_percent(metric.get("grossMarginTTM")),
        operating_margin=_percent(metric.get("operatingMarginTTM")),
        profit_margin=_percent(metric.get("netProfitMarginTTM")),
        free_cash_flow=_number(metric.get("freeCashFlowPerShareTTM")),
        debt_to_equity=_number(metric.get("totalDebt/totalEquityQuarterly")),
        return_on_equity=_percent(metric.get("roeTTM")),
        exchange=profile.get("exchange"),
        country=profile.get("country"),
        currency=profile.get("currency"),
        primary_provider="finnhub",
    )
    data.provider_sources = _sources_for(data, fetched_at)
    data.field_sources = dict(data.provider_sources)
    return data


def _sources_for(data: TickerData, fetched_at: str) -> dict[str, dict[str, Any]]:
    sources = {}
    for field, value in data.to_dict().items():
        if field in {"provider_sources", "missing_fields", "stale_fields", "warnings", "errors", "confidence_adjustment", "data_quality", "primary_provider"}:
            continue
        if value not in (None, [], {}):
            sources[field] = ProviderField(value=value, provider="finnhub", fetched_at=fetched_at, confidence=0.85, notes=["Finnhub normalized field"], source_endpoint="finnhub").to_dict()
    return sources


def _market_cap(value: Any) -> float | None:
    number = _number(value)
    return number * 1_000_000 if number is not None else None


def _percent(value: Any) -> float | None:
    number = _number(value)
    if number is None:
        return None
    return number / 100 if abs(number) > 1 else number


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _sanitize(text: str) -> str:
    api_key = get_env("ALPHAHUNTER_FINNHUB_API_KEY")
    return text.replace(api_key, "[REDACTED]") if api_key else text
