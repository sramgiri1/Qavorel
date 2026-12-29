"""Fetch and cache provider data for S&P and emerging universes."""

from __future__ import annotations

import time
from typing import Any, Callable

from ..config import resolve_path
from ..providers.provider_router import ProviderRouter
from .provider_cache_loader import load_provider_cache, write_canonical_provider_cache
from .sp500_constituents import load_sp500_constituents
from .watchlist_controls import load_watchlist_controls, normalize_ticker
from ..emerging_leaders.emerging_universe import _load_seed_rows

CORE_HISTORY_PERIOD = "5y"
DEFAULT_BATCH_SIZE = 25
DEFAULT_THROTTLE_SECONDS = 0.15
DEFAULT_MAX_TICKERS = 900


def collect_refresh_tickers(config: dict[str, Any] | None = None, *, include_emerging_seeds: bool = True) -> list[str]:
    config = config or {}
    constituents, _meta = load_sp500_constituents(config)
    tickers = [normalize_ticker(item.ticker) for item in constituents if normalize_ticker(item.ticker)]
    controls = load_watchlist_controls(config)
    for ticker in list(controls.get("manual_include") or {}) + list(controls.get("watchlist") or []):
        if ticker and ticker not in tickers:
            tickers.append(ticker)
    if include_emerging_seeds:
        inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
        for row in _load_seed_rows(inputs, config):
            ticker = normalize_ticker(row.get("ticker"))
            if ticker and ticker not in tickers:
                tickers.append(ticker)
    excluded = set(controls.get("excluded_tickers") or [])
    return [ticker for ticker in tickers if ticker and ticker not in excluded]


def refresh_universe_provider_data(
    config: dict[str, Any] | None = None,
    *,
    tickers: list[str] | None = None,
    provider_mode: str = "cache-first",
    period: str = CORE_HISTORY_PERIOD,
    batch_size: int = DEFAULT_BATCH_SIZE,
    throttle_seconds: float = DEFAULT_THROTTLE_SECONDS,
    max_tickers: int = DEFAULT_MAX_TICKERS,
    router: Any | None = None,
    fetch_ticker: Callable[[str, str], Any] | None = None,
    cache_dir: str | None = None,
) -> dict[str, Any]:
    config = config or {}
    cache_dir = cache_dir or (config.get("input_files") or {}).get("provider_cache_dir") or "projects/alphahunter/output/nightly/provider_cache"
    resolve_path(cache_dir).mkdir(parents=True, exist_ok=True)
    universe = tickers or collect_refresh_tickers(config)
    universe = universe[: max(0, int(max_tickers))]
    live_allowed = provider_mode not in {"cache-only", "local-outputs-only"}
    active_router = router
    if fetch_ticker is None:
        if active_router is None:
            mode = provider_mode if live_allowed else "cache-only"
            if mode == "live":
                mode = "cache-first"
            active_router = ProviderRouter(
                config.get("provider_config_file"),
                provider_mode=mode,
                max_fmp_calls=config.get("max_fmp_calls"),
            )
        fetch_ticker = active_router.fetch_ticker
    fetched = 0
    cache_hits = 0
    failed: list[dict[str, str]] = []
    refreshed: list[str] = []
    for index, ticker in enumerate(universe, start=1):
        existing, path = load_provider_cache(ticker, cache_dir)
        history = existing.get("price_history") if isinstance(existing.get("price_history"), list) else []
        if history and len(history) >= 756 and path:
            cache_hits += 1
            refreshed.append(ticker)
            continue
        if not live_allowed:
            failed.append({"ticker": ticker, "reason": "cache_miss_live_disabled"})
            continue
        try:
            data = fetch_ticker(ticker, period)
            payload = data.to_dict() if hasattr(data, "to_dict") else dict(data)
            write_canonical_provider_cache(ticker, payload, cache_dir)
            fetched += 1
            refreshed.append(ticker)
        except Exception as exc:
            failed.append({"ticker": ticker, "reason": f"{type(exc).__name__}: {exc}"})
        if throttle_seconds and index % max(1, int(batch_size)) == 0:
            time.sleep(float(throttle_seconds))
    if active_router is not None and hasattr(active_router, "write_provider_logs"):
        try:
            active_router.write_provider_logs("projects/alphahunter/output/nightly")
        except Exception:
            pass
    return {
        "requested": len(universe),
        "refreshed": len(refreshed),
        "fetched": fetched,
        "cache_hits": cache_hits,
        "failed": failed,
        "failed_count": len(failed),
        "period": period,
        "provider_mode": provider_mode,
        "cache_dir": str(resolve_path(cache_dir)),
        "live_allowed": live_allowed,
    }
