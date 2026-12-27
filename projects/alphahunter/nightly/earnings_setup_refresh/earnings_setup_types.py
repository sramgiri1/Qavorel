"""Shared types for earnings setup refresh."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class EarningsSetupRefreshConfig:
    enabled: bool = True
    refresh_ohlcv_for_liquidity_passed: bool = True
    ohlcv_lookback_days: int = 260
    minimum_ohlcv_bars: int = 80
    preferred_ohlcv_bars: int = 200
    max_yfinance_ohlcv_calls: int = 25
    max_fmp_ohlcv_calls: int = 10
    use_fmp_historical_fallback: bool = True
    skip_early_blocked_candidates: bool = True
    max_age_trading_days: int = 2
    allow_previous_completed_session: bool = True
    quote_ohlcv_mismatch_threshold_pct: float = 30.0

    @classmethod
    def from_config(cls, config: dict[str, Any] | None) -> "EarningsSetupRefreshConfig":
        config = config or {}
        refresh = config.get("earnings_setup_refresh", {}) if isinstance(config.get("earnings_setup_refresh"), dict) else {}
        freshness = config.get("ohlcv_freshness", {}) if isinstance(config.get("ohlcv_freshness"), dict) else {}
        return cls(
            enabled=bool(refresh.get("enabled", True)),
            refresh_ohlcv_for_liquidity_passed=bool(refresh.get("refresh_ohlcv_for_liquidity_passed", True)),
            ohlcv_lookback_days=int(refresh.get("ohlcv_lookback_days", 260) or 260),
            minimum_ohlcv_bars=int(refresh.get("minimum_ohlcv_bars", freshness.get("require_minimum_bars", 80)) or 80),
            preferred_ohlcv_bars=int(refresh.get("preferred_ohlcv_bars", freshness.get("warn_if_bars_less_than", 200)) or 200),
            max_yfinance_ohlcv_calls=int(refresh.get("max_yfinance_ohlcv_calls", 25) or 0),
            max_fmp_ohlcv_calls=int(refresh.get("max_fmp_ohlcv_calls", 10) or 0),
            use_fmp_historical_fallback=bool(refresh.get("use_fmp_historical_fallback", True)),
            skip_early_blocked_candidates=bool(refresh.get("skip_early_blocked_candidates", True)),
            max_age_trading_days=int(freshness.get("max_age_trading_days", 2) or 2),
            allow_previous_completed_session=bool(freshness.get("allow_previous_completed_session", True)),
            quote_ohlcv_mismatch_threshold_pct=float(refresh.get("quote_ohlcv_mismatch_threshold_pct", 30.0) or 30.0),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EarningsSetupAttempt:
    ticker: str
    quote_status: str = "unknown"
    quote_provider: str = "unknown"
    ohlcv_status: str = "unknown"
    ohlcv_provider: str = "unavailable"
    technical_status: str = "unknown"
    setup_status: str = "unknown"
    setup_plan_available: bool = False
    missing_fields: list[str] = field(default_factory=list)
    reason: str = ""
    recommended_next_step: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

