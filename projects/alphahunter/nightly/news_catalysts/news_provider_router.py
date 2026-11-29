"""Provider routing for live news/catalyst checks."""

from __future__ import annotations

from typing import Any

from .alpha_vantage_news_provider import AlphaVantageNewsProvider
from .finnhub_company_news_provider import FinnhubCompanyNewsProvider
from .fmp_stock_news_provider import FMPStockNewsProvider
from .local_news_cache import load_cached_events, write_cached_events
from .marketaux_capability_probe import (
    ensure_marketaux_capabilities,
    load_marketaux_capabilities,
    marketaux_capability_probe_due,
    marketaux_symbol_news_available,
)
from .marketaux_news_provider import MarketauxNewsProvider
from .news_config import NewsCatalystConfig
from .news_types import NewsCatalystEvent

TERMINAL_LIVE_STATUSES = {"succeeded", "no_results"}
MARKETAUX_RESTRICTED_SKIP_STATUS = "marketaux_skipped_due_to_restricted_capability"
FALLBACK_STATUSES = {
    "usage_limit_reached",
    "restricted",
    MARKETAUX_RESTRICTED_SKIP_STATUS,
    "rate_limited",
    "unauthorized",
    "not_configured",
    "failed",
    "timeout",
    "invalid_response",
}


def fetch_news_for_tickers(
    tickers: list[str],
    *,
    config: NewsCatalystConfig,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    provider_config = provider_config or {}
    events_by_ticker: dict[str, list[NewsCatalystEvent]] = {}
    diagnostics: list[dict[str, Any]] = []
    routing: dict[str, dict[str, Any]] = {}
    calls_made = 0
    providers = _providers(config, provider_config)
    provider_mode = config.provider_mode
    allow_live = provider_mode not in {"cache-only", "local-outputs-only"}
    no_call_mode = provider_mode in {"cache-only", "local-outputs-only"}
    capability_probe = _maybe_refresh_marketaux_capabilities(
        config,
        provider_config,
        allow_live=allow_live,
        calls_remaining=max(0, int(config.max_news_calls or 0) - calls_made),
    )
    if capability_probe:
        diagnostics.append(capability_probe)
        calls_made += int(capability_probe.get("provider_calls_made") or 0)
    marketaux_probe_budget_blocked = bool(
        capability_probe
        and capability_probe.get("event") == "marketaux_capability_probe_skipped"
        and capability_probe.get("error_type") == "news_budget_exhausted"
    )
    for raw_ticker in tickers:
        ticker = str(raw_ticker or "").upper().strip()
        if not ticker:
            continue
        events: list[NewsCatalystEvent] = []
        used_provider = ""
        source_path = ""
        provider_status = "unavailable"
        attempts: list[dict[str, Any]] = []
        stale_cache: tuple[list[NewsCatalystEvent], str, str] | None = None
        for provider_name in config.ordered_providers():
            cache_provider = provider_name.replace("-", "_")
            if cache_provider == "marketaux" and marketaux_probe_budget_blocked:
                attempt = {
                    "ticker": ticker,
                    "provider": "marketaux",
                    "provider_status": "rate_limited",
                    "success": False,
                    "error_type": "capability_probe_budget_exhausted",
                    "message": "Marketaux skipped because the capability probe could not run within the remaining news-call budget.",
                }
                attempts.append(attempt)
                diagnostics.append(attempt)
                continue
            capability_skip = _marketaux_capability_skip(cache_provider, config)
            if capability_skip:
                attempt = {"ticker": ticker, "provider": cache_provider, **capability_skip}
                attempts.append(attempt)
                diagnostics.append(attempt)
                continue
            cached, cache_status, cache_path = load_cached_events(
                ticker,
                cache_provider,
                config.news_lookback_hours,
                freshness_max_hours=config.news_cache_fresh_hours or config.freshness_max_hours,
                stale_max_hours=config.news_cache_stale_hours,
            )
            if cache_status in {"fresh", "fresh_empty"} and (cached or cache_path is not None):
                events = cached
                used_provider = cache_provider
                source_path = str(cache_path or "")
                provider_status = "cache_fresh"
                attempt = {
                    "ticker": ticker,
                    "provider": cache_provider,
                    "provider_status": "cache_fresh",
                    "success": True,
                    "cache_status": "fresh",
                    "event_count": len(cached),
                    "source_path": source_path,
                }
                attempts.append(attempt)
                diagnostics.append(attempt)
                break
            if cached and cache_status == "stale" and stale_cache is None:
                stale_cache = (cached, cache_status, str(cache_path or ""))
            if provider_name in {"local_cache", "local-cache"} or not allow_live:
                if cached:
                    events = cached
                    used_provider = cache_provider
                    source_path = str(cache_path or "")
                    provider_status = "cache_fresh" if cache_status == "fresh" else "cache_stale"
                    attempt = {
                        "ticker": ticker,
                        "provider": cache_provider,
                        "provider_status": provider_status,
                        "success": cache_status == "fresh",
                        "cache_status": cache_status,
                        "event_count": len(cached),
                        "source_path": source_path,
                    }
                    attempts.append(attempt)
                    diagnostics.append(attempt)
                    break
                attempt = {
                    "ticker": ticker,
                    "provider": cache_provider,
                    "provider_status": "not_configured" if no_call_mode else "failed",
                    "success": False,
                    "cache_status": cache_status,
                    "error_type": "cache_miss",
                }
                attempts.append(attempt)
                diagnostics.append(attempt)
                continue
            if calls_made >= config.max_news_calls:
                attempt = {"ticker": ticker, "provider": provider_name, "provider_status": "rate_limited", "success": False, "error_type": "news_budget_exhausted"}
                attempts.append(attempt)
                diagnostics.append(attempt)
                continue
            provider = providers.get(provider_name.replace("-", "_"))
            if provider is None or not provider.available:
                attempt = {"ticker": ticker, "provider": provider_name, "provider_status": "not_configured", "success": False, "error_type": "missing_provider_or_key"}
                attempts.append(attempt)
                diagnostics.append(attempt)
                continue
            calls_made += 1
            normalized_provider_name = provider_name.replace("-", "_")
            if normalized_provider_name == "finnhub":
                fetched, diag = provider.fetch(ticker, lookback_hours=config.news_lookback_hours, limit=config.max_headlines_per_ticker)
            elif normalized_provider_name == "marketaux":
                fetched, diag = provider.fetch(ticker, lookback_hours=config.news_lookback_hours, limit=config.marketaux_limit)
            else:
                fetched, diag = provider.fetch(ticker, limit=config.max_headlines_per_ticker)
            diag = _normalize_attempt_diag(diag, ticker, provider_name)
            attempts.append(diag)
            diagnostics.append(diag)
            status = str(diag.get("provider_status") or "failed")
            if status in TERMINAL_LIVE_STATUSES:
                provider_status = status
                used_provider = provider_name.replace("-", "_")
                source_path = str(write_cached_events(ticker, provider_name.replace("-", "_"), config.news_lookback_hours, fetched))
                events = fetched or []
                break
            if status == "restricted" and not config.fallback_on_restricted_provider:
                provider_status = status
                break
            if fetched and status not in FALLBACK_STATUSES:
                source_path = str(write_cached_events(ticker, provider_name.replace("-", "_"), config.news_lookback_hours, fetched))
                events = fetched
                used_provider = provider_name.replace("-", "_")
                provider_status = "succeeded"
                break
        if not events and provider_status == "unavailable" and stale_cache and config.allow_stale_cache_for_analysis_only:
            events, _, source_path = stale_cache
            provider_status = "cache_stale"
            used_provider = "local_cache"
        if provider_status == "unavailable" and attempts:
            provider_status = _terminal_status_from_attempts(attempts)
        for event in events:
            if not event.provider and used_provider:
                event.provider = used_provider
            if source_path and source_path not in event.warnings:
                event.warnings.append(f"source_path={source_path}")
        events_by_ticker[ticker] = events
        routing[ticker] = {
            "ticker": ticker,
            "provider_selected": used_provider,
            "provider_status": provider_status,
            "providers_attempted": attempts,
            "headline_count": len(events),
            "source_path": source_path,
            "news_source_mode": _source_mode(provider_status, provider_mode, no_call_mode),
            "live_news_verified": provider_status in {"succeeded", "no_results"} and used_provider not in {"local_cache"},
        }
    return {
        "events_by_ticker": events_by_ticker,
        "diagnostics": diagnostics,
        "routing": routing,
        "news_provider_calls_made": calls_made,
        "provider_mode": provider_mode,
    }


def _providers(config: NewsCatalystConfig, provider_config: dict[str, Any]) -> dict[str, Any]:
    providers: dict[str, Any] = {}
    requested = set(config.ordered_providers())
    if "marketaux" in requested or "auto" in requested:
        if config.marketaux_enabled:
            marketaux_provider_config = {
                **provider_config,
                "marketaux_news": {
                    **(provider_config.get("marketaux_news", {}) if isinstance(provider_config.get("marketaux_news"), dict) else {}),
                    "language": config.marketaux_language,
                    "must_have_entities": config.marketaux_must_have_entities,
                    "filter_entities": config.marketaux_filter_entities,
                    "group_similar": config.marketaux_group_similar,
                },
            }
            providers["marketaux"] = MarketauxNewsProvider(marketaux_provider_config)
    if "fmp" in requested:
        providers["fmp"] = FMPStockNewsProvider(provider_config)
    if "finnhub" in requested or "auto" in requested:
        providers["finnhub"] = FinnhubCompanyNewsProvider(provider_config)
    if "alpha_vantage" in requested or "alpha-vantage" in requested:
        providers["alpha_vantage"] = AlphaVantageNewsProvider(provider_config)
    return providers


def _maybe_refresh_marketaux_capabilities(
    config: NewsCatalystConfig,
    provider_config: dict[str, Any],
    *,
    allow_live: bool,
    calls_remaining: int,
) -> dict[str, Any] | None:
    if not allow_live or not config.marketaux_enabled or not config.marketaux_run_capability_probe_once_per_day:
        return None
    if "marketaux" not in {item.replace("-", "_") for item in config.ordered_providers()}:
        return None
    existing = load_marketaux_capabilities()
    if existing and not marketaux_capability_probe_due(existing, max_age_hours=config.marketaux_capability_probe_max_age_hours):
        return None
    if calls_remaining < 2:
        return {
            "ticker": "",
            "provider": "marketaux",
            "provider_status": "rate_limited",
            "success": False,
            "event": "marketaux_capability_probe_skipped",
            "error_type": "news_budget_exhausted",
            "provider_calls_made": 0,
            "message": "Marketaux capability probe needs two requests and the remaining news-call budget is lower than two.",
        }
    probe = ensure_marketaux_capabilities(
        provider_config=provider_config,
        max_age_hours=config.marketaux_capability_probe_max_age_hours,
    )
    capabilities = probe.get("capabilities", {})
    return {
        "ticker": "",
        "provider": "marketaux",
        "provider_status": str(capabilities.get("last_probe_status") or "unknown"),
        "success": bool(capabilities.get("symbol_news_available")),
        "event": "marketaux_capability_probe_refreshed",
        "provider_calls_made": int(probe.get("provider_calls_made") or 0),
        "recommended_mode": capabilities.get("recommended_mode"),
        "generic_news_available": capabilities.get("generic_news_available"),
        "symbol_news_available": capabilities.get("symbol_news_available"),
    }


def _marketaux_capability_skip(provider_name: str, config: NewsCatalystConfig) -> dict[str, Any] | None:
    if provider_name != "marketaux" or not config.marketaux_skip_provider_if_capability_restricted:
        return None
    if config.force_marketaux_news_call or config.marketaux_allow_manual_marketaux_retry:
        return None
    capabilities = load_marketaux_capabilities()
    available = marketaux_symbol_news_available(capabilities)
    if available is not False:
        return None
    probe_status = str(capabilities.get("symbol_probe_status") or capabilities.get("last_probe_status") or "restricted")
    mode = str(capabilities.get("recommended_mode") or "")
    if config.marketaux_skip_runtime_calls_when_fallback_only and mode == "fallback_only":
        provider_status = MARKETAUX_RESTRICTED_SKIP_STATUS
    else:
        provider_status = "restricted" if probe_status == "endpoint_access_restricted" else probe_status
        if provider_status not in FALLBACK_STATUSES:
            provider_status = "restricted"
    return {
        "provider_status": provider_status,
        "success": False,
        "error_type": "capability_probe_skip",
        "capability_status": probe_status,
        "recommended_mode": capabilities.get("recommended_mode"),
        "generic_news_available": capabilities.get("generic_news_available"),
        "symbol_news_available": capabilities.get("symbol_news_available"),
        "runtime_calls_skipped": True,
        "skip_reason": probe_status,
        "message": _capability_message(capabilities),
    }


def _capability_message(capabilities: dict[str, Any]) -> str:
    mode = str(capabilities.get("recommended_mode") or "")
    if mode == "generic_only":
        return "Marketaux generic news available, but ticker/entity-filtered news unavailable; using fallback for ticker-level gate."
    if mode in {"fallback_only", "disabled"}:
        return "Marketaux ticker-level news unavailable for current key/plan; using fallback provider when available."
    return "Marketaux capability probe says ticker-level provider should be skipped."


def _normalize_attempt_diag(diag: dict[str, Any], ticker: str, provider_name: str) -> dict[str, Any]:
    item = dict(diag or {})
    item.setdefault("ticker", ticker)
    item.setdefault("provider", provider_name.replace("-", "_"))
    status = str(item.get("provider_status") or "").strip()
    if not status:
        status = _status_from_legacy_diag(item)
    item["provider_status"] = status
    item["success"] = status in TERMINAL_LIVE_STATUSES
    return item


def _status_from_legacy_diag(diag: dict[str, Any]) -> str:
    if diag.get("success"):
        return "succeeded" if int(diag.get("event_count") or 0) > 0 else "no_results"
    error_type = str(diag.get("error_type") or "").lower()
    message = str(diag.get("error_message") or diag.get("error_message_sanitized") or "").lower()
    if error_type in {"missing_provider_or_key", "missing_api_key"}:
        return "not_configured"
    if error_type in {"rate_limited", "budget_exhausted", "news_budget_exhausted"}:
        return "rate_limited"
    if error_type in {"unauthorized"}:
        return "unauthorized"
    if error_type in {"timeout"}:
        return "timeout"
    if "restricted" in message or "subscription" in message or "premium" in message or "current plan" in message:
        return "restricted"
    return "failed"


def _terminal_status_from_attempts(attempts: list[dict[str, Any]]) -> str:
    statuses = [str(item.get("provider_status") or "") for item in attempts if isinstance(item, dict)]
    live_statuses = [status for status in statuses if status and status not in {"failed", "not_configured"}]
    for status in (
        "usage_limit_reached",
        "rate_limited",
        "unauthorized",
        MARKETAUX_RESTRICTED_SKIP_STATUS,
        "restricted",
        "timeout",
        "invalid_response",
        "failed",
        "not_configured",
    ):
        if status in live_statuses or (status == "not_configured" and statuses and all(item in {"not_configured", "missing"} for item in statuses)):
            return status
    return "unavailable"


def _source_mode(provider_status: str, provider_mode: str, no_call_mode: bool) -> str:
    if no_call_mode:
        return "local_cache_no_call"
    if provider_status in {"succeeded", "no_results"}:
        return "live_provider"
    if provider_status == "cache_fresh":
        return "fresh_local_cache"
    if provider_status == "cache_stale":
        return "stale_local_cache"
    return "provider_unavailable"
