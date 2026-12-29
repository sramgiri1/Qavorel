"""Fallback router for nightly scanner providers."""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND
from projects.alphahunter.providers.etrade_market_data_provider import PROVIDER_CAPABILITIES, write_quote_provider_routing

from ..config import resolve_path
from .cache import ProviderCache
from .data_quality import evaluate_data_quality
from .env_loader import get_env
from .env_loader import env_status, load_provider_env
from .provider_errors import ProviderError
from .provider_registry import ProviderRegistry, load_provider_config
from .provider_report import write_provider_report
from .provider_types import ProviderConflict, ProviderErrorRecord, ProviderField, ProviderRunSummary, TickerData


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ProviderRouter:
    def __init__(
        self,
        provider_config_path: str | Path | None = None,
        *,
        forced_provider: str | None = None,
        no_cache: bool = False,
        refresh_cache: bool = False,
        provider_mode: str | None = None,
        request_timeout_seconds: int | None = None,
        max_fmp_calls: int | None = None,
        progress: bool = False,
        verbose_provider: bool = False,
        heartbeat_path: str | Path | None = None,
        total_tickers: int | None = None,
    ) -> None:
        self.provider_config = load_provider_config(provider_config_path) if provider_config_path else load_provider_config()
        self.provider_mode = _normalize_provider_mode(provider_mode or get_env("ALPHAHUNTER_PROVIDER_MODE") or self.provider_config.get("provider_mode") or "cache-first")
        self.provider_config["provider_mode"] = self.provider_mode
        _apply_provider_mode(self.provider_config, self.provider_mode)
        _apply_runtime_overrides(self.provider_config, request_timeout_seconds, max_fmp_calls)
        if no_cache:
            self.provider_config.setdefault("cache", {})["enabled"] = False
        self.refresh_cache = refresh_cache
        load_provider_env(
            settings.get("api_key_env")
            for settings in self.provider_config.get("enabled_providers", {}).values()
            if settings.get("api_key_env")
        )
        self.registry = ProviderRegistry(self.provider_config)
        self.cache = ProviderCache(self.provider_config.get("cache", {}))
        self.forced_provider = forced_provider
        self.failures: list[dict[str, Any]] = []
        self.field_sources: list[dict[str, Any]] = []
        self.provider_conflicts: list[dict[str, Any]] = []
        self.fallback_counts: Counter[str] = Counter()
        self.field_source_counts: Counter[str] = Counter()
        self.tickers_requested = 0
        self.tickers_successful = 0
        self.tickers_failed = 0
        self.low_quality_count = 0
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.cache_activity: list[dict[str, Any]] = []
        self.runtime_events: list[dict[str, Any]] = self.provider_config.setdefault("_runtime_events", [])
        self.fmp_budget_state: dict[str, Any] = self.provider_config.setdefault("_fmp_budget_state", _initial_budget_state(self.provider_config))
        self.progress = progress
        self.verbose_provider = verbose_provider
        self.heartbeat_path = resolve_path(heartbeat_path) if heartbeat_path else None
        self.total_tickers = total_tickers
        self._started = time.monotonic()
        self._last_progress = 0.0

    @property
    def provider_order(self) -> list[str]:
        if self.provider_mode == "yfinance-only":
            return ["yfinance"] if "yfinance" in self.registry.providers else []
        if self.provider_mode == "fmp-live":
            return ["fmp"] if "fmp" in self.registry.providers else []
        return self.registry.ordered_provider_names(self.forced_provider)

    @property
    def providers_available(self) -> list[str]:
        return self.registry.available_providers()

    def fetch_ticker(self, ticker: str, period: str = "1y") -> TickerData:
        self.tickers_requested += 1
        ticker_started = time.monotonic()
        self._heartbeat("provider_fetch", current_ticker=ticker)
        provider_failures: list[str] = []
        conflicts: list[str] = []
        merged: TickerData | None = None
        first_success_provider = None

        for provider_name in self.provider_order:
            if self._provider_runtime_exceeded():
                message = "provider runtime budget exceeded"
                self._record_failure(ticker, provider_name, "runtime_guard", "ProviderRuntimeExceeded", message)
                self.runtime_events.append(_runtime_event(provider_name, ticker, "provider_runtime_exceeded", message))
                provider_failures.append(provider_name)
                break
            if self._ticker_runtime_exceeded(ticker_started):
                message = "ticker provider runtime budget exceeded"
                self._record_failure(ticker, provider_name, "runtime_guard", "TickerRuntimeExceeded", message)
                self.runtime_events.append(_runtime_event(provider_name, ticker, "ticker_runtime_exceeded", message))
                provider_failures.append(provider_name)
                break
            provider = self.registry.get_provider(provider_name)
            try:
                available = bool(provider.is_available)
            except Exception as exc:
                self._record_failure(ticker, provider_name, "availability", type(exc).__name__, str(exc))
                provider_failures.append(provider_name)
                continue
            if not available:
                self._record_failure(ticker, provider_name, "availability", "ProviderUnavailable", "missing API key or disabled")
                provider_failures.append(provider_name)
                continue
            data = None
            cache_key = f"all_{period}"
            ttl = self._ttl_seconds("fundamentals")
            if not self.refresh_cache:
                cached = self.cache.get(provider_name, ticker, cache_key, ttl)
                self._record_cache_activity(provider_name, ticker, cache_key, cache_hit=bool(cached), cache_write_attempted=False)
                if cached:
                    data = TickerData.from_dict(cached)
                    data.warnings.append(f"cache_hit:{provider_name}")
            if data is None:
                if self.provider_mode in {"cache-only", "local-outputs-only"}:
                    self._record_failure(ticker, provider_name, "cache_only", "ProviderLiveDisabled", f"live provider call skipped in {self.provider_mode} mode")
                    provider_failures.append(provider_name)
                    continue
                if provider_name == "fmp" and self._fmp_budget_exhausted():
                    self._record_failure(ticker, provider_name, "fmp_budget", "FMPBudgetExhausted", "FMP live-call budget exhausted")
                    provider_failures.append(provider_name)
                    continue
                self._heartbeat("provider_fetch", current_ticker=ticker)
                result = provider.get_all_data(ticker, period)
                if not result.success or not result.data:
                    message = "; ".join(result.errors or ["empty provider response"])
                    self._record_failure(ticker, provider_name, "get_all_data", "ProviderResponseError", message)
                    provider_failures.append(provider_name)
                    continue
                data = result.data
                cache_path = self.cache.set(provider_name, ticker, cache_key, data.to_dict())
                self._record_cache_activity(provider_name, ticker, cache_key, cache_hit=False, cache_write_attempted=True, cache_write_succeeded=cache_path.exists(), cache_path=str(cache_path))
            if first_success_provider is None:
                first_success_provider = provider_name
            merged, new_conflicts = self._merge(merged, data)
            conflicts.extend(new_conflicts)
            if self._has_required_scan_data(merged) and not self._needs_later_preferred_provider(merged, provider_name):
                if provider_name != self.provider_config.get("primary_provider"):
                    self.fallback_counts[provider_name] += 1
                break

        if not merged:
            self.tickers_failed += 1
            details = "; ".join(
                f"{item.get('provider')}:{item.get('error_type')}:{item.get('error_message_sanitized')}"
                for item in self.failures
                if item.get("ticker") == ticker
            )
            raise ProviderError(f"all providers failed for {ticker}" + (f" ({details})" if details else ""))

        quality = evaluate_data_quality(
            merged,
            self.provider_config,
            provider_failures=provider_failures,
            fallback_used=bool(first_success_provider and first_success_provider != self.provider_config.get("primary_provider")),
            conflicts=conflicts,
        )
        merged.data_quality = quality.to_dict()
        merged.data_quality_score = quality.quality_score
        merged.data_quality_band = quality.quality_band
        merged.confidence_adjustment = quality.confidence_adjustment
        merged.missing_fields = quality.missing_fields
        if quality.quality_band in {"low", "very_low"}:
            self.low_quality_count += 1
        self._record_field_sources(ticker, merged)
        self.tickers_successful += 1
        self._heartbeat("provider_fetch", current_ticker=ticker)
        return merged

    def write_provider_logs(self, output_dir: str | Path) -> dict[str, Path]:
        directory = resolve_path(output_dir) / "provider_logs"
        directory.mkdir(parents=True, exist_ok=True)
        summary = self.summary().to_dict()
        paths = {
            "latest_provider_summary": directory / "latest_provider_summary.json",
            "provider_failures": directory / "provider_failures.json",
            "provider_field_sources": directory / "provider_field_sources.json",
            "provider_conflicts": directory / "provider_conflicts.json",
            "fmp_budget_usage": directory / "fmp_budget_usage.json",
            "provider_cache_activity": directory / "provider_cache_activity.json",
            "provider_runtime_events": directory / "provider_runtime_events.json",
        }
        paths["latest_provider_summary"].write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["provider_failures"].write_text(json.dumps(self.failures, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["provider_field_sources"].write_text(json.dumps(self.field_sources, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["provider_conflicts"].write_text(json.dumps(self.provider_conflicts, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["fmp_budget_usage"].write_text(json.dumps(self.fmp_budget_state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["provider_cache_activity"].write_text(json.dumps(self.cache_activity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths["provider_runtime_events"].write_text(json.dumps(self.runtime_events, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        report_paths = write_provider_report(
            output_dir,
            summary,
            self.field_sources,
            self.failures,
            self.provider_conflicts,
            fmp_key_status=env_status("ALPHAHUNTER_FMP_API_KEY"),
        )
        paths.update(report_paths)
        routing_paths = write_quote_provider_routing(self.provider_config)
        paths.update({key: Path(value) for key, value in routing_paths.items()})
        return paths

    def summary(self) -> ProviderRunSummary:
        enabled = [name for name, settings in self.provider_config.get("enabled_providers", {}).items() if settings.get("enabled")]
        return ProviderRunSummary(
            generated_at=utc_now(),
            provider_mode=self.provider_config.get("provider_mode", "fallback"),
            providers_enabled=enabled,
            providers_available=self.providers_available,
            primary_provider=self.provider_config.get("primary_provider", "fmp"),
            fallback_providers=self.provider_config.get("fallback_providers", []),
            tickers_requested=self.tickers_requested,
            tickers_successful=self.tickers_successful,
            tickers_failed=self.tickers_failed,
            provider_failure_count=len(self.failures),
            provider_conflict_count=len(self.provider_conflicts),
            field_source_counts=dict(self.field_source_counts),
            fallback_counts=dict(self.fallback_counts),
            cache_hit_count=self.cache.hits,
            cache_miss_count=self.cache.misses,
            low_quality_count=self.low_quality_count,
            warnings=self.warnings,
            errors=self.errors,
            fmp_base_url=(self.provider_config.get("fmp", {}) if isinstance(self.provider_config.get("fmp", {}), dict) else {}).get("base_url", "https://financialmodelingprep.com/stable"),
            fmp_endpoint_family="stable" if "stable" in str((self.provider_config.get("fmp", {}) if isinstance(self.provider_config.get("fmp", {}), dict) else {}).get("base_url", "https://financialmodelingprep.com/stable")) else "legacy",
            fmp_requests_attempted=int(self.fmp_budget_state.get("requests_attempted", 0)),
            fmp_requests_succeeded=int(self.fmp_budget_state.get("requests_succeeded", 0)),
            fmp_requests_failed=int(self.fmp_budget_state.get("requests_failed", 0)),
            fmp_circuit_breaker_open=bool(self.fmp_budget_state.get("circuit_breaker_open", False)),
        )

    def _record_cache_activity(
        self,
        provider: str,
        ticker: str,
        cache_key: str,
        *,
        cache_hit: bool,
        cache_write_attempted: bool,
        cache_write_succeeded: bool = False,
        cache_path: str | None = None,
        error_sanitized: str | None = None,
    ) -> None:
        self.cache_activity.append({
            "timestamp": utc_now(),
            "provider": provider,
            "ticker": ticker,
            "cache_key": cache_key,
            "cache_hit": cache_hit,
            "cache_write_attempted": cache_write_attempted,
            "cache_write_succeeded": cache_write_succeeded,
            "cache_path": cache_path or str(self.cache.path_for(provider, ticker, cache_key)),
            "error_sanitized": _sanitize(error_sanitized or ""),
        })

    def _heartbeat(self, stage: str, *, current_ticker: str | None = None) -> None:
        if not self.heartbeat_path:
            return
        payload = {
            "status": "running",
            "current_stage": stage,
            "current_ticker": current_ticker,
            "completed_tickers": self.tickers_successful + self.tickers_failed,
            "total_tickers": self.total_tickers,
            "provider_attempts": self.tickers_requested,
            "provider_failures": len(self.failures),
            "provider_mode": self.provider_mode,
            "fmp_calls_attempted": self.fmp_budget_state.get("requests_attempted", 0),
            "fmp_calls_succeeded": self.fmp_budget_state.get("requests_succeeded", 0),
            "fmp_budget_max_live_calls": self.fmp_budget_state.get("max_live_calls_per_run"),
            "heartbeat_at": utc_now(),
            "pid": os.getpid(),
        }
        self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        self.heartbeat_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        now = time.monotonic()
        if self.progress and now - self._last_progress >= 15:
            self._last_progress = now
            total = self.total_tickers or "?"
            print(
                f"[{PRODUCT_BRAND}] Stage: {stage} | {payload['completed_tickers']}/{total} tickers | "
                f"FMP calls {payload['fmp_calls_attempted']}/{payload['fmp_budget_max_live_calls']} | "
                f"failures {payload['provider_failures']}",
                flush=True,
            )

    def _provider_runtime_exceeded(self) -> bool:
        runtime = self.provider_config.get("provider_runtime", {}) if isinstance(self.provider_config.get("provider_runtime", {}), dict) else {}
        max_seconds = int(runtime.get("max_provider_runtime_seconds", 0) or 0)
        return bool(max_seconds and time.monotonic() - self._started >= max_seconds)

    def _ticker_runtime_exceeded(self, ticker_started: float) -> bool:
        runtime = self.provider_config.get("provider_runtime", {}) if isinstance(self.provider_config.get("provider_runtime", {}), dict) else {}
        max_seconds = int(runtime.get("max_ticker_provider_seconds", 0) or 0)
        return bool(max_seconds and time.monotonic() - ticker_started >= max_seconds)

    def _fmp_budget_exhausted(self) -> bool:
        if not self.fmp_budget_state.get("enabled", True):
            return False
        return int(self.fmp_budget_state.get("requests_attempted", 0)) >= int(self.fmp_budget_state.get("max_live_calls_per_run", 25))

    def _merge(self, base: TickerData | None, incoming: TickerData) -> tuple[TickerData, list[str]]:
        if base is None:
            if incoming.field_sources:
                incoming.provider_sources.update(incoming.field_sources)
            return incoming, []
        conflicts = []
        for field in _MERGE_FIELDS:
            current = getattr(base, field)
            candidate = getattr(incoming, field)
            if current is None and candidate is not None:
                setattr(base, field, candidate)
                self._copy_field_source(base, incoming, field)
            elif current not in (None, [], {}) and candidate not in (None, [], {}) and self._incoming_preferred(field, base, incoming):
                old_source = base.provider_sources.get(field, {})
                setattr(base, field, candidate)
                self._copy_field_source(base, incoming, field)
                if old_source.get("provider") and old_source.get("provider") != incoming.primary_provider:
                    base.warnings.append(f"{field} replaced by preferred provider {incoming.primary_provider}")
            elif current is not None and candidate is not None and field in {"latest_price", "market_cap"}:
                threshold = self._conflict_threshold(field)
                difference = _conflict_pct(current, candidate)
                if difference > threshold:
                    current_provider = base.provider_sources.get(field, {}).get("provider", "unknown")
                    incoming_provider = incoming.provider_sources.get(field, {}).get("provider", incoming.primary_provider or "unknown")
                    note = f"{field} conflict between {current_provider} and {incoming_provider}"
                    conflicts.append(note)
                    base.warnings.append(note)
                    conflict = ProviderConflict(
                        field_name=field,
                        provider_a=current_provider,
                        value_a=current,
                        provider_b=incoming_provider,
                        value_b=candidate,
                        difference_percent=round(difference, 3),
                        severity="high" if difference > threshold * 2 else "medium",
                        resolution=f"kept {base.provider_sources.get(field, {}).get('provider', 'existing')} value",
                    ).to_dict()
                    conflict["ticker"] = base.ticker
                    self.provider_conflicts.append(conflict)
                    base.provider_conflicts.append(conflict)
        # Prefer yfinance price history in M3 because it is already stable in M1.
        if incoming.primary_provider == "yfinance" and incoming.price_history and self._incoming_preferred("price_history", base, incoming):
            base.price_history = incoming.price_history
            base.provider_sources["price_history"] = incoming.provider_sources.get("price_history", ProviderField(incoming.price_history, "yfinance", utc_now(), source_endpoint="yfinance").to_dict())
            base.field_sources["price_history"] = base.provider_sources["price_history"]
        base.warnings.extend(incoming.warnings)
        base.errors.extend(incoming.errors)
        base.formulas_used.update(incoming.formulas_used)
        return base, conflicts

    def _has_required_scan_data(self, data: TickerData) -> bool:
        return bool(data.latest_price is not None and data.price_history)

    def _record_failure(self, ticker: str, provider: str, stage: str, error_type: str, message: str) -> None:
        sanitized = _sanitize(message)
        record = ProviderErrorRecord(ticker, provider, stage, error_type, sanitized, utc_now()).to_dict()
        self.failures.append(record)

    def _record_field_sources(self, ticker: str, data: TickerData) -> None:
        sources = data.field_sources or data.provider_sources
        for field, source in sources.items():
            provider = source.get("provider", "unknown")
            self.field_source_counts[provider] += 1
            self.field_sources.append({
                "ticker": ticker,
                "field": field,
                "provider": provider,
                "fetched_at": source.get("fetched_at"),
                "source_endpoint": source.get("source_endpoint"),
                "confidence": source.get("confidence"),
                "notes": source.get("notes", []),
            })

    def _ttl_seconds(self, data_type: str) -> int:
        cache_config = self.provider_config.get("cache", {})
        if data_type == "quote":
            return int(cache_config.get("quote_ttl_minutes", 30)) * 60
        if data_type == "prices":
            return int(cache_config.get("price_history_ttl_hours", 12)) * 3600
        if data_type == "profile":
            return int(cache_config.get("company_profile_ttl_hours", 168)) * 3600
        return int(cache_config.get("fundamentals_ttl_hours", 24)) * 3600

    def provider_order_for(self, capability: str) -> list[str]:
        if capability in {"news", "catalysts"}:
            return [name for name in ["fmp", "finnhub", "local_cache"] if name == "local_cache" or name in self.registry.providers]
        if capability in {"historical_ohlcv", "price_history"}:
            return [name for name in ["local_cache", "yfinance", "fmp"] if name == "local_cache" or name in self.registry.providers]
        if capability in {"earnings_calendar"}:
            return ["nasdaq", "fmp"]
        if capability in {"quote", "quotes", "batch_quotes", "spread"}:
            preferred = ["etrade", "yfinance", "fmp", "local_cache"]
            return [name for name in preferred if name == "local_cache" or name in self.registry.providers]
        return self.provider_order

    def provider_capabilities(self) -> dict[str, dict[str, bool]]:
        return PROVIDER_CAPABILITIES

    def _copy_field_source(self, base: TickerData, incoming: TickerData, field: str) -> None:
        source = incoming.field_sources.get(field) or incoming.provider_sources.get(field)
        if source:
            base.provider_sources[field] = source
            base.field_sources[field] = source

    def _incoming_preferred(self, field: str, base: TickerData, incoming: TickerData) -> bool:
        preferences = self.provider_config.get("field_preference", {}).get(field, [])
        incoming_provider = incoming.primary_provider or incoming.provider_sources.get(field, {}).get("provider")
        current_provider = base.provider_sources.get(field, {}).get("provider")
        if not preferences or incoming_provider == current_provider:
            return False
        try:
            incoming_rank = preferences.index(incoming_provider)
        except ValueError:
            incoming_rank = len(preferences)
        try:
            current_rank = preferences.index(current_provider)
        except ValueError:
            current_rank = len(preferences)
        return incoming_rank < current_rank

    def _needs_later_preferred_provider(self, data: TickerData, current_provider: str) -> bool:
        order = self.provider_order
        try:
            current_index = order.index(current_provider)
        except ValueError:
            return False
        later_available = set(order[current_index + 1:])
        preferences = self.provider_config.get("field_preference", {})
        for field, providers in preferences.items():
            if getattr(data, field, None) in (None, [], {}):
                continue
            source_provider = data.provider_sources.get(field, {}).get("provider", current_provider)
            if not providers or providers[0] == source_provider:
                continue
            if any(provider in later_available for provider in providers[: providers.index(source_provider) if source_provider in providers else len(providers)]):
                return True
        return False

    def _conflict_threshold(self, field: str) -> float:
        validation = self.provider_config.get("validation", {})
        legacy = self.provider_config.get("data_quality", {})
        if field == "latest_price":
            return float(validation.get("warn_on_price_conflict_percentage", legacy.get("warn_on_price_conflict_percentage", 3)))
        return float(validation.get("warn_on_market_cap_conflict_percentage", legacy.get("warn_on_market_cap_conflict_percentage", 10)))


_MERGE_FIELDS = [
    "company_name",
    "sector",
    "industry",
    "description",
    "exchange",
    "country",
    "currency",
    "latest_price",
    "latest_price_time",
    "market_cap",
    "shares_outstanding",
    "average_volume",
    "average_dollar_volume_30d",
    "price_history",
    "revenue",
    "revenue_ttm",
    "revenue_growth",
    "earnings_growth",
    "gross_margin",
    "operating_margin",
    "profit_margin",
    "free_cash_flow",
    "free_cash_flow_ttm",
    "total_debt",
    "total_cash",
    "shareholders_equity",
    "debt_to_equity",
    "return_on_equity",
    "earnings_date",
    "upcoming_earnings_date",
    "last_earnings_date",
    "recent_news",
    "analyst_events",
]


def _conflict_pct(left: float, right: float) -> float:
    if left == 0:
        return 0
    return abs(left - right) / abs(left) * 100


def _sanitize(message: str) -> str:
    return message.replace("apikey=", "apikey=[REDACTED]").replace("token=", "token=[REDACTED]")


def _normalize_provider_mode(value: str) -> str:
    normalized = str(value or "cache-first").strip().lower().replace("_", "-")
    allowed = {"live", "cache-first", "cache-only", "local-outputs-only", "yfinance-only", "fmp-live", "fallback"}
    if normalized not in allowed:
        return "cache-first"
    return "cache-first" if normalized == "fallback" else normalized


def _apply_provider_mode(config: dict[str, Any], provider_mode: str) -> None:
    enabled = config.setdefault("enabled_providers", {})
    if provider_mode == "yfinance-only":
        for name, settings in enabled.items():
            settings["enabled"] = name == "yfinance"
        config["primary_provider"] = "yfinance"
        config["fallback_providers"] = []
    elif provider_mode == "fmp-live":
        for name, settings in enabled.items():
            settings["enabled"] = name == "fmp"
        config["primary_provider"] = "fmp"
        config["fallback_providers"] = []
    elif provider_mode in {"cache-only", "local-outputs-only"}:
        config.setdefault("cache", {})["enabled"] = True
    elif provider_mode == "cache-first":
        config.setdefault("cache", {})["enabled"] = True


def _apply_runtime_overrides(config: dict[str, Any], request_timeout_seconds: int | None, max_fmp_calls: int | None) -> None:
    runtime = config.setdefault("provider_runtime", {})
    if request_timeout_seconds:
        runtime["request_timeout_seconds"] = int(request_timeout_seconds)
    runtime.setdefault("connect_timeout_seconds", 5)
    runtime.setdefault("read_timeout_seconds", 10)
    runtime.setdefault("request_timeout_seconds", 15)
    runtime.setdefault("max_retries", 1)
    runtime.setdefault("retry_delay_seconds", 2)
    runtime.setdefault("max_provider_runtime_seconds", 180)
    runtime.setdefault("max_ticker_provider_seconds", 20)
    runtime.setdefault("circuit_breaker_failure_count", 5)
    budget = config.setdefault("fmp_budget", {})
    budget.setdefault("enabled", True)
    budget.setdefault("max_live_calls_per_run", 25)
    budget.setdefault("max_live_calls_per_ticker", 2)
    budget.setdefault("prefer_cache", True)
    budget.setdefault("stop_when_budget_exhausted", True)
    if max_fmp_calls is not None:
        budget["max_live_calls_per_run"] = int(max_fmp_calls)
    config.setdefault("_fmp_budget_state", _initial_budget_state(config))
    state = config["_fmp_budget_state"]
    state["max_live_calls_per_run"] = int(budget.get("max_live_calls_per_run", 25))
    state["max_live_calls_per_ticker"] = int(budget.get("max_live_calls_per_ticker", 2))


def _initial_budget_state(config: dict[str, Any]) -> dict[str, Any]:
    budget = config.get("fmp_budget", {}) if isinstance(config.get("fmp_budget", {}), dict) else {}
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


def _runtime_event(provider: str, ticker: str, event_type: str, message: str) -> dict[str, Any]:
    return {
        "timestamp": utc_now(),
        "provider": provider,
        "ticker": ticker,
        "event_type": event_type,
        "message": _sanitize(message),
    }
