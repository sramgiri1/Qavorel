"""Small Financial Modeling Prep API client used by the nightly provider."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any

from .env_loader import get_env


@dataclass
class FMPClientResponse:
    success: bool
    endpoint: str
    data: Any = None
    status_code: int | None = None
    error_type: str | None = None
    error_message_sanitized: str | None = None
    warnings: list[str] = field(default_factory=list)
    cache_hit: bool = False
    endpoint_name: str | None = None
    endpoint_family: str = "stable"
    url_path_sanitized: str | None = None
    stable_migration_required: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


FMP_STABLE_ENDPOINTS = {
    "profile": "/profile",
    "quote": "/quote",
    "historical_price_eod_full": "/historical-price-eod/full",
    "income_statement": "/income-statement",
    "balance_sheet_statement": "/balance-sheet-statement",
    "cash_flow_statement": "/cash-flow-statement",
    "ratios": "/ratios",
    "sp500_constituent": "/sp500-constituent",
    "earnings_calendar": "/earnings-calendar",
    "stock_news": "/news/stock",
}

LEGACY_ENDPOINT_ALIASES = {
    "profile": "profile",
    "quote": "quote",
    "historical-price-full": "historical_price_eod_full",
    "income-statement": "income_statement",
    "balance-sheet-statement": "balance_sheet_statement",
    "cash-flow-statement": "cash_flow_statement",
    "ratios": "ratios",
}


class FMPClient:
    base_url = "https://financialmodelingprep.com/stable"

    def __init__(self, provider_config: dict[str, Any] | None = None, *, api_key: str | None = None, cache: Any | None = None) -> None:
        self.provider_config = provider_config or {}
        env_name = self.provider_config.get("api_key_env", "ALPHAHUNTER_FMP_API_KEY")
        self.api_key = api_key or get_env(env_name)
        self.cache = cache
        fmp_config = self.provider_config.get("fmp", {}) if isinstance(self.provider_config.get("fmp", {}), dict) else {}
        self.base_url = (
            get_env("ALPHAHUNTER_FMP_BASE_URL")
            or fmp_config.get("base_url")
            or self.provider_config.get("base_url")
            or self.base_url
        ).rstrip("/")
        self.use_stable_endpoints = bool(fmp_config.get("use_stable_endpoints", True))
        self.legacy_endpoints_enabled = bool(fmp_config.get("legacy_endpoints_enabled", False))
        self.endpoint_family = "stable" if self.use_stable_endpoints and "/stable" in self.base_url else "legacy"
        runtime = self.provider_config.get("provider_runtime", {}) if isinstance(self.provider_config.get("provider_runtime", {}), dict) else {}
        legacy_timeouts = self.provider_config.get("timeouts", {}) if isinstance(self.provider_config.get("timeouts", {}), dict) else {}
        self.timeout = int(runtime.get("request_timeout_seconds", legacy_timeouts.get("per_request_seconds", 15)))
        retry_config = self.provider_config.get("retry", {}) if isinstance(self.provider_config.get("retry", {}), dict) else {}
        self.max_retries = int(runtime.get("max_retries", retry_config.get("max_retries", 1))) if retry_config.get("enabled", True) else 0
        self.backoff_seconds = float(runtime.get("retry_delay_seconds", retry_config.get("backoff_seconds", 2)))
        self.circuit_breaker_failure_count = int(runtime.get("circuit_breaker_failure_count", 5))
        self.runtime_events: list[dict[str, Any]] = self.provider_config.setdefault("_runtime_events", [])
        self.fmp_budget: dict[str, Any] = self.provider_config.setdefault("_fmp_budget_state", _initial_budget(self.provider_config))
        self._consecutive_failures = 0

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def build_fmp_url(self, endpoint_name: str, params: dict[str, Any] | None = None, *, redacted: bool = False) -> str:
        endpoint = FMP_STABLE_ENDPOINTS.get(endpoint_name)
        if not endpoint:
            raise ValueError(f"unsupported FMP stable endpoint: {endpoint_name}")
        return self.build_url(endpoint_name, params, redacted=redacted)

    def build_url(self, endpoint: str, params: dict[str, Any] | None = None, *, redacted: bool = False) -> str:
        endpoint_name, normalized_endpoint, normalized_params, _legacy_detected = self._normalize_endpoint(endpoint, params)
        normalized_params["apikey"] = "[REDACTED]" if redacted else (self.api_key or "")
        query = urllib.parse.urlencode(normalized_params)
        return f"{self.base_url}{normalized_endpoint}?{query}"

    def request_json(self, endpoint: str, params: dict[str, Any] | None = None, *, data_type: str = "generic", ticker: str = "") -> FMPClientResponse:
        endpoint_name, normalized_endpoint, normalized_params, legacy_detected = self._normalize_endpoint(endpoint, params)
        if legacy_detected and not self.legacy_endpoints_enabled:
            self.fmp_budget["circuit_breaker_open"] = True
            self.fmp_budget["circuit_breaker_opened_at"] = _utc_now()
            self._record_event(
                "fmp_legacy_endpoint_blocked",
                normalized_endpoint,
                ticker,
                data_type,
                endpoint_name=endpoint_name,
                error_type="legacy_endpoint",
                stable_migration_required=True,
            )
            return FMPClientResponse(
                False,
                normalized_endpoint,
                error_type="legacy_endpoint",
                error_message_sanitized="legacy FMP endpoint blocked; stable endpoint migration required",
                endpoint_name=endpoint_name,
                endpoint_family="legacy",
                url_path_sanitized=normalized_endpoint,
                stable_migration_required=True,
            )
        if not self.api_key:
            return FMPClientResponse(False, normalized_endpoint, error_type="missing_api_key", error_message_sanitized="missing API key", endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=normalized_endpoint)
        if self._circuit_open():
            self._record_event("fmp_circuit_open_skip", normalized_endpoint, ticker, data_type, endpoint_name=endpoint_name, error_type="circuit_open")
            return FMPClientResponse(False, normalized_endpoint, error_type="circuit_open", error_message_sanitized="FMP circuit breaker is open", endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=normalized_endpoint)
        if not self._budget_allows_call(ticker):
            self._record_event("fmp_budget_skip", normalized_endpoint, ticker, data_type, endpoint_name=endpoint_name, error_type="budget_exhausted")
            return FMPClientResponse(False, normalized_endpoint, error_type="budget_exhausted", error_message_sanitized="FMP live-call budget exhausted", endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=normalized_endpoint)
        cache_key = f"fmp_client_{data_type}"
        if self.cache is not None and ticker:
            cached = self.cache.get("fmp", ticker, cache_key, _ttl_seconds(self.provider_config, data_type))
            if cached is not None:
                return FMPClientResponse(True, normalized_endpoint, data=cached, cache_hit=True, endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=normalized_endpoint)
        last_response: FMPClientResponse | None = None
        attempts = self.max_retries + 1
        for attempt in range(attempts):
            self._record_budget_attempt(ticker)
            self._record_event("fmp_request_attempt", normalized_endpoint, ticker, data_type, endpoint_name=endpoint_name, attempt=attempt + 1)
            response = self._request_once(endpoint_name, normalized_endpoint, normalized_params)
            if response.success:
                self._record_budget_success()
                self._consecutive_failures = 0
                response.data = _normalize_response_data(endpoint_name, response.data)
                self._record_event("fmp_request_success", normalized_endpoint, ticker, data_type, endpoint_name=endpoint_name, status_code=response.status_code, attempt=attempt + 1)
                if self.cache is not None and ticker:
                    self.cache.set("fmp", ticker, cache_key, response.data)
                return response
            last_response = response
            self._record_budget_failure()
            self._consecutive_failures += 1
            self._record_event(
                "fmp_request_failure",
                normalized_endpoint,
                ticker,
                data_type,
                endpoint_name=endpoint_name,
                status_code=response.status_code,
                error_type=response.error_type,
                error_message_sanitized=response.error_message_sanitized,
                attempt=attempt + 1,
                stable_migration_required=response.stable_migration_required,
            )
            if self._consecutive_failures >= self.circuit_breaker_failure_count:
                self.fmp_budget["circuit_breaker_open"] = True
                self.fmp_budget["circuit_breaker_opened_at"] = _utc_now()
                self._record_event("fmp_circuit_opened", normalized_endpoint, ticker, data_type, endpoint_name=endpoint_name, error_type=response.error_type, stable_migration_required=response.stable_migration_required)
                break
            if response.error_type in {"unauthorized", "legacy_endpoint", "invalid_json", "empty_response"}:
                break
            if attempt < attempts - 1:
                time.sleep(min(self.backoff_seconds * (attempt + 1), 5))
        return last_response or FMPClientResponse(False, normalized_endpoint, error_type="unknown_error", error_message_sanitized="unknown provider error", endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=normalized_endpoint)

    def get_company_profile(self, ticker: str) -> FMPClientResponse:
        return self.request_json("profile", {"symbol": ticker}, data_type="profile", ticker=ticker)

    def get_quote(self, ticker: str) -> FMPClientResponse:
        return self.request_json("quote", {"symbol": ticker}, data_type="quote", ticker=ticker)

    def get_historical_prices(self, ticker: str, period: str = "1y") -> FMPClientResponse:
        return self.request_json("historical_price_eod_full", {"symbol": ticker}, data_type=f"prices_{period}", ticker=ticker)

    def get_income_statement(self, ticker: str, period: str = "quarter") -> FMPClientResponse:
        return self.request_json("income_statement", {"symbol": ticker, "period": period, "limit": "8"}, data_type="income", ticker=ticker)

    def get_balance_sheet(self, ticker: str, period: str = "quarter") -> FMPClientResponse:
        return self.request_json("balance_sheet_statement", {"symbol": ticker, "period": period, "limit": "8"}, data_type="balance", ticker=ticker)

    def get_cash_flow_statement(self, ticker: str, period: str = "quarter") -> FMPClientResponse:
        return self.request_json("cash_flow_statement", {"symbol": ticker, "period": period, "limit": "8"}, data_type="cash_flow", ticker=ticker)

    def get_key_metrics(self, ticker: str, period: str = "quarter") -> FMPClientResponse:
        return FMPClientResponse(False, "key_metrics", error_type="endpoint_unavailable", error_message_sanitized="stable key metrics endpoint is not configured", endpoint_name="key_metrics", endpoint_family=self.endpoint_family)

    def get_ratios(self, ticker: str, period: str = "quarter") -> FMPClientResponse:
        return self.request_json("ratios", {"symbol": ticker, "period": period, "limit": "8"}, data_type="ratios", ticker=ticker)

    def get_earnings_calendar(self, ticker: str) -> FMPClientResponse:
        return self.request_json("earnings_calendar", {"symbol": ticker}, data_type="earnings_calendar", ticker=ticker)

    def get_earnings_calendar_for_date(self, start_date: str, end_date: str | None = None) -> FMPClientResponse:
        return self.request_json(
            "earnings_calendar",
            {"from": start_date, "to": end_date or start_date},
            data_type="earnings_calendar",
            ticker="earnings_calendar",
        )

    def get_stock_news(self, ticker: str, limit: int = 10) -> FMPClientResponse:
        return self.request_json("stock_news", {"symbols": ticker, "limit": str(limit)}, data_type="news", ticker=ticker)

    def _request_once(self, endpoint_name: str, endpoint: str, params: dict[str, Any]) -> FMPClientResponse:
        url = self.build_url(endpoint_name, params)
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as response:
                status_code = getattr(response, "status", None) or getattr(response, "code", None)
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = _read_http_error_body(exc)
            error_type = _http_error_type(exc.code, body)
            return FMPClientResponse(False, endpoint, status_code=exc.code, error_type=error_type, error_message_sanitized=_sanitize(body or str(exc), self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint, stable_migration_required=error_type == "legacy_endpoint")
        except TimeoutError as exc:
            return FMPClientResponse(False, endpoint, error_type="timeout", error_message_sanitized=_sanitize(str(exc), self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)
        except Exception as exc:
            error_type = "timeout" if "timed out" in str(exc).lower() else "network_error"
            return FMPClientResponse(False, endpoint, error_type=error_type, error_message_sanitized=_sanitize(f"{type(exc).__name__}: {exc}", self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            return FMPClientResponse(False, endpoint, status_code=status_code, error_type="invalid_json", error_message_sanitized=_sanitize(str(exc), self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)
        if _looks_like_legacy_error(data):
            return FMPClientResponse(False, endpoint, data=data, status_code=status_code, error_type="legacy_endpoint", error_message_sanitized=_sanitize(_error_text(data), self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint, stable_migration_required=True)
        if _looks_like_error(data):
            return FMPClientResponse(False, endpoint, data=data, status_code=status_code, error_type="provider_error", error_message_sanitized=_sanitize(_error_text(data), self.api_key), endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)
        if data in (None, "", [], {}):
            return FMPClientResponse(False, endpoint, status_code=status_code, error_type="empty_response", error_message_sanitized="empty provider response", endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)
        return FMPClientResponse(True, endpoint, data=data, status_code=status_code, endpoint_name=endpoint_name, endpoint_family=self.endpoint_family, url_path_sanitized=endpoint)

    def _normalize_endpoint(self, endpoint: str, params: dict[str, Any] | None) -> tuple[str, str, dict[str, Any], bool]:
        normalized_params = dict(params or {})
        if endpoint in FMP_STABLE_ENDPOINTS:
            return endpoint, FMP_STABLE_ENDPOINTS[endpoint], normalized_params, False
        if endpoint in FMP_STABLE_ENDPOINTS.values():
            name = next(name for name, path in FMP_STABLE_ENDPOINTS.items() if path == endpoint)
            return name, endpoint, normalized_params, False
        if endpoint.startswith("/"):
            parts = [part for part in endpoint.split("/") if part]
            if parts:
                alias = LEGACY_ENDPOINT_ALIASES.get(parts[0])
                if alias:
                    if len(parts) > 1 and "symbol" not in normalized_params:
                        normalized_params["symbol"] = parts[1]
                    return alias, FMP_STABLE_ENDPOINTS[alias], normalized_params, True
        if endpoint.startswith("http") or "/api/v" in endpoint:
            return endpoint, endpoint, normalized_params, True
        raise ValueError(f"unsupported FMP endpoint: {endpoint}")

    def _circuit_open(self) -> bool:
        return bool(self.fmp_budget.get("circuit_breaker_open"))

    def _budget_allows_call(self, ticker: str) -> bool:
        budget = self.fmp_budget
        if not budget.get("enabled", True):
            return True
        max_live = int(budget.get("max_live_calls_per_run", 25))
        max_per_ticker = int(budget.get("max_live_calls_per_ticker", 2))
        attempted = int(budget.get("requests_attempted", 0))
        per_ticker = budget.setdefault("requests_by_ticker", {})
        ticker_attempted = int(per_ticker.get(ticker or "_unknown", 0))
        allowed = attempted < max_live and ticker_attempted < max_per_ticker
        if not allowed:
            budget["requests_skipped_due_to_budget"] = int(budget.get("requests_skipped_due_to_budget", 0)) + 1
        return allowed

    def _record_budget_attempt(self, ticker: str) -> None:
        budget = self.fmp_budget
        budget["requests_attempted"] = int(budget.get("requests_attempted", 0)) + 1
        per_ticker = budget.setdefault("requests_by_ticker", {})
        key = ticker or "_unknown"
        per_ticker[key] = int(per_ticker.get(key, 0)) + 1

    def _record_budget_success(self) -> None:
        self.fmp_budget["requests_succeeded"] = int(self.fmp_budget.get("requests_succeeded", 0)) + 1

    def _record_budget_failure(self) -> None:
        self.fmp_budget["requests_failed"] = int(self.fmp_budget.get("requests_failed", 0)) + 1

    def _record_event(self, event_type: str, endpoint: str, ticker: str, data_type: str, **extra: Any) -> None:
        event = {
            "timestamp": _utc_now(),
            "provider": "fmp",
            "event_type": event_type,
            "ticker": ticker,
            "endpoint_family": extra.pop("endpoint_family", self.endpoint_family),
            "endpoint_name": extra.get("endpoint_name"),
            "url_path_sanitized": endpoint,
            "data_type": data_type,
            **extra,
        }
        if event.get("error_message_sanitized"):
            event["error_message_sanitized"] = _sanitize(str(event["error_message_sanitized"]), self.api_key)
        self.runtime_events.append(event)


def _http_error_type(status_code: int, body: str = "") -> str:
    if status_code == 403 and "legacy endpoint" in body.lower():
        return "legacy_endpoint"
    if status_code in {401, 403}:
        return "unauthorized"
    if status_code == 429:
        return "rate_limited"
    return "http_error"


def _ttl_seconds(provider_config: dict[str, Any], data_type: str) -> int:
    cache_config = provider_config.get("cache", {}) if isinstance(provider_config.get("cache", {}), dict) else {}
    if data_type == "quote":
        return int(cache_config.get("quote_ttl_minutes", 30)) * 60
    if data_type.startswith("prices"):
        return int(cache_config.get("price_history_ttl_hours", 12)) * 3600
    if data_type == "profile":
        return int(cache_config.get("company_profile_ttl_hours", 168)) * 3600
    if data_type == "earnings":
        return int(cache_config.get("earnings_ttl_hours", 24)) * 3600
    if data_type == "news":
        return int(cache_config.get("news_ttl_hours", 6)) * 3600
    return int(cache_config.get("fundamentals_ttl_hours", 24)) * 3600


def _sanitize(message: str, api_key: str | None) -> str:
    sanitized = message
    if api_key:
        sanitized = sanitized.replace(api_key, "[REDACTED]")
    return sanitized.replace("apikey=", "apikey=[REDACTED]")


def _read_http_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read(1000).decode("utf-8", errors="replace")
    except Exception:
        return str(exc)


def _looks_like_legacy_error(data: Any) -> bool:
    return "legacy endpoint" in _error_text(data).lower()


def _looks_like_error(data: Any) -> bool:
    text = _error_text(data).lower()
    return bool(text and ("error" in text or "invalid api key" in text))


def _error_text(data: Any) -> str:
    if isinstance(data, dict):
        for key in ("Error Message", "error", "message"):
            if data.get(key):
                return str(data.get(key))
    return ""


def _normalize_response_data(endpoint_name: str, data: Any) -> Any:
    if endpoint_name == "profile":
        return _normalize_rows(data, _normalize_profile_row)
    if endpoint_name == "quote":
        return _normalize_rows(data, _normalize_quote_row)
    if endpoint_name == "historical_price_eod_full":
        if isinstance(data, dict) and isinstance(data.get("historical"), list):
            data = dict(data)
            data["historical"] = [_normalize_price_row(row) for row in data["historical"] if isinstance(row, dict)]
            return data
        return _normalize_rows(data, _normalize_price_row)
    return data


def _normalize_rows(data: Any, normalizer) -> Any:
    if isinstance(data, list):
        return [normalizer(row) for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        return normalizer(data)
    return data


def _normalize_profile_row(row: dict[str, Any]) -> dict[str, Any]:
    output = dict(row)
    aliases = {
        "company_name": "companyName",
        "name": "companyName",
        "market_cap": "mktCap",
        "exchange": "exchangeShortName",
    }
    for source, target in aliases.items():
        if source in output and target not in output:
            output[target] = output[source]
    return output


def _normalize_quote_row(row: dict[str, Any]) -> dict[str, Any]:
    output = dict(row)
    aliases = {
        "avg_volume": "avgVolume",
        "market_cap": "marketCap",
        "previous_close": "previousClose",
        "day_low": "dayLow",
        "day_high": "dayHigh",
        "year_low": "yearLow",
        "year_high": "yearHigh",
    }
    for source, target in aliases.items():
        if source in output and target not in output:
            output[target] = output[source]
    return output


def _normalize_price_row(row: dict[str, Any]) -> dict[str, Any]:
    output = dict(row)
    if "adjusted_close" in output and "adjClose" not in output:
        output["adjClose"] = output["adjusted_close"]
    return output


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _initial_budget(provider_config: dict[str, Any]) -> dict[str, Any]:
    budget = provider_config.get("fmp_budget", {}) if isinstance(provider_config.get("fmp_budget", {}), dict) else {}
    return {
        "enabled": bool(budget.get("enabled", True)),
        "max_live_calls_per_run": int(budget.get("max_live_calls_per_run", 25)),
        "max_live_calls_per_ticker": int(budget.get("max_live_calls_per_ticker", 2)),
        "prefer_cache": bool(budget.get("prefer_cache", True)),
        "stop_when_budget_exhausted": bool(budget.get("stop_when_budget_exhausted", True)),
        "requests_attempted": 0,
        "requests_succeeded": 0,
        "requests_failed": 0,
        "requests_skipped_due_to_budget": 0,
        "requests_by_ticker": {},
        "circuit_breaker_open": False,
        "circuit_breaker_opened_at": None,
    }
