"""Configuration helpers for live gainer discovery."""

from __future__ import annotations

from typing import Any


DEFAULT_LIVE_GAINERS_CONFIG = {
    "enabled": True,
    "run_before_email": True,
    "provider_mode": "same_as_run",
    "max_live_gainer_provider_calls": 25,
    "include_market_gainers": True,
    "include_sp500_gainers": True,
    "include_manual_seed_tickers": True,
    "min_price": 3,
    "min_dollar_volume": 10_000_000,
    "top_market_gainers_count": 25,
    "top_sp500_gainers_count": 25,
    "use_as_candidate_seed": True,
}


def resolve_live_gainers_config(config: dict[str, Any] | None = None, **overrides: Any) -> dict[str, Any]:
    config = config or {}
    raw = config.get("live_gainers") if isinstance(config.get("live_gainers"), dict) else {}
    resolved = {**DEFAULT_LIVE_GAINERS_CONFIG, **raw}
    for key, value in overrides.items():
        if value is not None:
            resolved[key] = value
    return resolved


def parse_seed_tickers(value: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        parts = value.replace(";", ",").split(",")
    else:
        parts = []
        for item in value:
            parts.extend(str(item).replace(";", ",").split(","))
    output: list[str] = []
    seen: set[str] = set()
    for part in parts:
        ticker = part.strip().upper().replace(".", "-")
        if ticker and ticker not in seen:
            seen.add(ticker)
            output.append(ticker)
    return output
