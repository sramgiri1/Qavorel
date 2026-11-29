"""Configuration helpers for the live news/catalyst gate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


DEFAULT_PROVIDER_ORDER = ["marketaux", "finnhub", "local_cache"]


@dataclass
class NewsCatalystConfig:
    enabled: bool = True
    run_before_final_selection: bool = True
    run_before_sandbox_selection: bool = True
    provider: str = "auto"
    provider_order: list[str] | None = None
    provider_mode: str = "cache-first"
    news_lookback_hours: int = 72
    freshness_max_hours: int = 24
    max_news_calls: int = 25
    max_news_calls_per_ticker: int = 1
    news_cache_fresh_hours: int = 24
    news_cache_stale_hours: int = 168
    max_headlines_per_ticker: int = 10
    marketaux_enabled: bool = True
    marketaux_limit: int = 3
    marketaux_batch_symbols: bool = False
    marketaux_batch_size: int = 5
    marketaux_language: str = "en"
    marketaux_must_have_entities: bool = True
    marketaux_filter_entities: bool = True
    marketaux_group_similar: bool = True
    marketaux_run_capability_probe_once_per_day: bool = True
    marketaux_focused_per_ticker_default: bool = True
    marketaux_max_calls_per_run: int = 25
    marketaux_max_calls_for_sandbox: int = 10
    marketaux_skip_provider_if_capability_restricted: bool = True
    marketaux_skip_runtime_calls_when_fallback_only: bool = True
    marketaux_capability_probe_max_age_hours: int = 24
    marketaux_allow_manual_marketaux_retry: bool = False
    force_marketaux_news_call: bool = False
    treat_restricted_provider_as_failure: bool = True
    fallback_on_restricted_provider: bool = True
    require_fresh_provider_or_cache_for_sandbox: bool = True
    allow_stale_cache_for_analysis_only: bool = True
    require_news_for_sandbox: bool = True
    allow_sandbox_with_news_unavailable: bool = False
    allow_sandbox_with_severe_negative_news: bool = False
    block_sandbox_if_news_unavailable: bool = True
    block_sandbox_if_news_stale: bool = True
    block_sandbox_on_severe_negative: bool = True
    downgrade_on_mixed_or_uncertain: bool = True
    email_include_top_headlines: bool = True
    email_max_headlines_per_ticker: int = 2
    news_risk_mode: str = "conservative"
    require_finnhub_for_sandbox: bool = False
    require_live_news_for_sandbox: bool = True
    allow_no_results_for_sandbox: bool = True
    allow_warning_for_sandbox: bool = True
    block_on_negative_high_or_severe: bool = True
    block_on_provider_unavailable: bool = True

    def ordered_providers(self) -> list[str]:
        if self.provider and self.provider not in {"auto", ""}:
            return [self.provider.replace("-", "_")]
        return list(self.provider_order or DEFAULT_PROVIDER_ORDER)

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "run_before_final_selection": self.run_before_final_selection,
            "run_before_sandbox_selection": self.run_before_sandbox_selection,
            "provider": self.provider,
            "provider_order": self.ordered_providers(),
            "provider_mode": self.provider_mode,
            "news_lookback_hours": self.news_lookback_hours,
            "freshness_max_hours": self.freshness_max_hours,
            "max_news_calls": self.max_news_calls,
            "max_news_calls_per_ticker": self.max_news_calls_per_ticker,
            "news_cache_fresh_hours": self.news_cache_fresh_hours,
            "news_cache_stale_hours": self.news_cache_stale_hours,
            "max_headlines_per_ticker": self.max_headlines_per_ticker,
            "marketaux_enabled": self.marketaux_enabled,
            "marketaux_limit": self.marketaux_limit,
            "marketaux_batch_symbols": self.marketaux_batch_symbols,
            "marketaux_batch_size": self.marketaux_batch_size,
            "marketaux_language": self.marketaux_language,
            "marketaux_must_have_entities": self.marketaux_must_have_entities,
            "marketaux_filter_entities": self.marketaux_filter_entities,
            "marketaux_group_similar": self.marketaux_group_similar,
            "marketaux_run_capability_probe_once_per_day": self.marketaux_run_capability_probe_once_per_day,
            "marketaux_focused_per_ticker_default": self.marketaux_focused_per_ticker_default,
            "marketaux_max_calls_per_run": self.marketaux_max_calls_per_run,
            "marketaux_max_calls_for_sandbox": self.marketaux_max_calls_for_sandbox,
            "marketaux_skip_provider_if_capability_restricted": self.marketaux_skip_provider_if_capability_restricted,
            "marketaux_skip_runtime_calls_when_fallback_only": self.marketaux_skip_runtime_calls_when_fallback_only,
            "marketaux_capability_probe_max_age_hours": self.marketaux_capability_probe_max_age_hours,
            "marketaux_allow_manual_marketaux_retry": self.marketaux_allow_manual_marketaux_retry,
            "force_marketaux_news_call": self.force_marketaux_news_call,
            "treat_restricted_provider_as_failure": self.treat_restricted_provider_as_failure,
            "fallback_on_restricted_provider": self.fallback_on_restricted_provider,
            "require_fresh_provider_or_cache_for_sandbox": self.require_fresh_provider_or_cache_for_sandbox,
            "allow_stale_cache_for_analysis_only": self.allow_stale_cache_for_analysis_only,
            "require_news_for_sandbox": self.require_news_for_sandbox,
            "allow_sandbox_with_news_unavailable": self.allow_sandbox_with_news_unavailable,
            "allow_sandbox_with_severe_negative_news": self.allow_sandbox_with_severe_negative_news,
            "block_sandbox_if_news_unavailable": self.block_sandbox_if_news_unavailable,
            "block_sandbox_if_news_stale": self.block_sandbox_if_news_stale,
            "block_sandbox_on_severe_negative": self.block_sandbox_on_severe_negative,
            "downgrade_on_mixed_or_uncertain": self.downgrade_on_mixed_or_uncertain,
            "email_include_top_headlines": self.email_include_top_headlines,
            "email_max_headlines_per_ticker": self.email_max_headlines_per_ticker,
            "news_risk_mode": self.news_risk_mode,
            "require_finnhub_for_sandbox": self.require_finnhub_for_sandbox,
            "require_live_news_for_sandbox": self.require_live_news_for_sandbox,
            "allow_no_results_for_sandbox": self.allow_no_results_for_sandbox,
            "allow_warning_for_sandbox": self.allow_warning_for_sandbox,
            "block_on_negative_high_or_severe": self.block_on_negative_high_or_severe,
            "block_on_provider_unavailable": self.block_on_provider_unavailable,
        }


def config_from_args(args: Any, provider_mode: str = "cache-first") -> NewsCatalystConfig:
    disabled = bool(getattr(args, "disable_news_catalyst_check", False))
    explicit = bool(getattr(args, "news_catalyst_check", False))
    enabled = explicit or not disabled
    max_calls = getattr(args, "max_news_calls", None)
    if max_calls is None:
        max_calls = 25
    return NewsCatalystConfig(
        enabled=enabled,
        provider=str(getattr(args, "news_provider", "auto") or "auto"),
        provider_mode=provider_mode,
        news_lookback_hours=int(getattr(args, "news_lookback_hours", 72) or 72),
        max_news_calls=int(max_calls or 0),
        marketaux_enabled=not bool(getattr(args, "disable_marketaux_news", False)),
        marketaux_limit=int(getattr(args, "marketaux_limit", 3) or 3),
        marketaux_batch_symbols=bool(getattr(args, "marketaux_batch_symbols", False)),
        marketaux_batch_size=int(getattr(args, "marketaux_batch_size", 5) or 5),
        marketaux_max_calls_per_run=int(max_calls or 25),
        force_marketaux_news_call=bool(getattr(args, "force_marketaux_news_call", False)),
        marketaux_allow_manual_marketaux_retry=bool(getattr(args, "force_marketaux_news_call", False)),
        freshness_max_hours=int(getattr(args, "news_cache_fresh_hours", 24) or 24) if hasattr(args, "news_cache_fresh_hours") else 24,
        news_cache_fresh_hours=int(getattr(args, "news_cache_fresh_hours", 24) or 24) if hasattr(args, "news_cache_fresh_hours") else 24,
        news_cache_stale_hours=int(getattr(args, "news_cache_stale_hours", 168) or 168) if hasattr(args, "news_cache_stale_hours") else 168,
        require_news_for_sandbox=bool(getattr(args, "require_news_for_sandbox", True)),
        allow_sandbox_with_news_unavailable=bool(getattr(args, "allow_sandbox_with_news_unavailable", False)),
        allow_sandbox_with_severe_negative_news=bool(getattr(args, "allow_sandbox_with_severe_negative_news", False)),
        news_risk_mode=str(getattr(args, "news_risk_mode", "conservative") or "conservative"),
        email_include_top_headlines=bool(getattr(args, "include_news_in_email", True)),
    )


def config_from_dict(data: dict[str, Any] | None, *, provider_mode: str = "cache-first") -> NewsCatalystConfig:
    data = data or {}
    marketaux_data = data.get("marketaux_news", {}) if isinstance(data.get("marketaux_news"), dict) else {}
    return NewsCatalystConfig(
        enabled=bool(data.get("enabled", True)),
        provider=str(data.get("provider", "auto") or "auto"),
        provider_order=list(data.get("provider_order") or DEFAULT_PROVIDER_ORDER),
        provider_mode=str(data.get("provider_mode") or provider_mode),
        news_lookback_hours=int(data.get("news_lookback_hours", 72) or 72),
        freshness_max_hours=int(data.get("freshness_max_hours", 24) or 24),
        max_news_calls_per_ticker=int(data.get("max_news_calls_per_ticker", 1) or 1),
        news_cache_fresh_hours=int(data.get("news_cache_fresh_hours", data.get("freshness_max_hours", 24)) or 24),
        news_cache_stale_hours=int(data.get("news_cache_stale_hours", 168) or 168),
        max_news_calls=int(data.get("max_news_calls", 25) or 0),
        max_headlines_per_ticker=int(data.get("max_headlines_per_ticker", 10) or 10),
        marketaux_enabled=bool(data.get("marketaux_enabled", marketaux_data.get("enabled", True))),
        marketaux_limit=int(data.get("marketaux_limit", marketaux_data.get("default_limit", 3)) or 3),
        marketaux_batch_symbols=bool(data.get("marketaux_batch_symbols", marketaux_data.get("batch_symbols", False))),
        marketaux_batch_size=int(data.get("marketaux_batch_size", marketaux_data.get("batch_size", 5)) or 5),
        marketaux_language=str(data.get("marketaux_language", marketaux_data.get("language", "en")) or "en"),
        marketaux_must_have_entities=bool(data.get("marketaux_must_have_entities", marketaux_data.get("must_have_entities", True))),
        marketaux_filter_entities=bool(data.get("marketaux_filter_entities", marketaux_data.get("filter_entities", True))),
        marketaux_group_similar=bool(data.get("marketaux_group_similar", marketaux_data.get("group_similar", True))),
        marketaux_run_capability_probe_once_per_day=bool(data.get("marketaux_run_capability_probe_once_per_day", marketaux_data.get("run_capability_probe_once_per_day", True))),
        marketaux_focused_per_ticker_default=bool(data.get("marketaux_focused_per_ticker_default", marketaux_data.get("focused_per_ticker_default", True))),
        marketaux_max_calls_per_run=int(data.get("marketaux_max_calls_per_run", marketaux_data.get("max_calls_per_run", data.get("max_calls_per_run", 25))) or 25),
        marketaux_max_calls_for_sandbox=int(data.get("marketaux_max_calls_for_sandbox", marketaux_data.get("max_calls_for_sandbox", data.get("max_calls_for_sandbox", 10))) or 10),
        marketaux_skip_provider_if_capability_restricted=bool(data.get("marketaux_skip_provider_if_capability_restricted", marketaux_data.get("skip_provider_if_capability_restricted", True))),
        marketaux_skip_runtime_calls_when_fallback_only=bool(data.get("marketaux_skip_runtime_calls_when_fallback_only", marketaux_data.get("skip_runtime_calls_when_fallback_only", True))),
        marketaux_capability_probe_max_age_hours=int(data.get("marketaux_capability_probe_max_age_hours", marketaux_data.get("capability_probe_max_age_hours", 24)) or 24),
        marketaux_allow_manual_marketaux_retry=bool(data.get("marketaux_allow_manual_marketaux_retry", marketaux_data.get("allow_manual_marketaux_retry", False))),
        force_marketaux_news_call=bool(data.get("force_marketaux_news_call", False)),
        treat_restricted_provider_as_failure=bool(data.get("treat_restricted_provider_as_failure", True)),
        fallback_on_restricted_provider=bool(data.get("fallback_on_restricted_provider", True)),
        require_fresh_provider_or_cache_for_sandbox=bool(data.get("require_fresh_provider_or_cache_for_sandbox", True)),
        allow_stale_cache_for_analysis_only=bool(data.get("allow_stale_cache_for_analysis_only", True)),
        require_news_for_sandbox=bool(data.get("require_news_for_sandbox", True)),
        allow_sandbox_with_news_unavailable=bool(data.get("allow_sandbox_with_news_unavailable", False)),
        allow_sandbox_with_severe_negative_news=bool(data.get("allow_sandbox_with_severe_negative_news", False)),
        block_sandbox_if_news_unavailable=bool(data.get("block_sandbox_if_news_unavailable", True)),
        block_sandbox_if_news_stale=bool(data.get("block_sandbox_if_news_stale", True)),
        block_sandbox_on_severe_negative=bool(data.get("block_sandbox_on_severe_negative", True)),
        downgrade_on_mixed_or_uncertain=bool(data.get("downgrade_on_mixed_or_uncertain", True)),
        email_include_top_headlines=bool(data.get("email_include_top_headlines", True)),
        email_max_headlines_per_ticker=int(data.get("email_max_headlines_per_ticker", 2) or 2),
        news_risk_mode=str(data.get("news_risk_mode", data.get("risk_mode", "conservative")) or "conservative"),
        require_finnhub_for_sandbox=bool(data.get("require_finnhub_for_sandbox", False)),
        require_live_news_for_sandbox=bool(data.get("require_live_news_for_sandbox", True)),
        allow_no_results_for_sandbox=bool(data.get("allow_no_results_for_sandbox", True)),
        allow_warning_for_sandbox=bool(data.get("allow_warning_for_sandbox", True)),
        block_on_negative_high_or_severe=bool(data.get("block_on_negative_high_or_severe", True)),
        block_on_provider_unavailable=bool(data.get("block_on_provider_unavailable", True)),
    )
