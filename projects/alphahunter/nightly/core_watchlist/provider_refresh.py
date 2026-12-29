"""Fetch and cache provider data for S&P and emerging universes."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from ..config import resolve_path
from ..providers.env_loader import env_status, load_provider_env
from ..providers.provider_router import ProviderRouter
from .provider_cache_loader import (
    DEFAULT_TTL_SECONDS,
    cache_payload_is_fresh,
    load_provider_cache,
    mark_canonical_cache_stale,
    write_canonical_provider_cache,
)
from .sp500_constituents import load_sp500_constituents
from .watchlist_controls import load_watchlist_controls, normalize_ticker
from ..emerging_leaders.emerging_universe import _load_seed_rows

CORE_HISTORY_PERIOD = "5y"
DEFAULT_BATCH_SIZE = 40
DEFAULT_THROTTLE_SECONDS = 0.05
DEFAULT_MAX_TICKERS = 900
DEFAULT_WORKERS = 8
DEFAULT_RUNTIME_SECONDS = 1200
DEFAULT_COVERAGE_FAIL = 0.70
DEFAULT_COVERAGE_WARN = 0.90


def collect_refresh_tickers(config: dict[str, Any] | None = None, *, include_emerging_seeds: bool = True) -> list[str]:
    config = config or {}
    controls = load_watchlist_controls(config)
    excluded = set(controls.get("excluded_tickers") or [])
    if controls.get("watchlist_restricted"):
        tickers = [normalize_ticker(ticker) for ticker in (controls.get("watchlist") or [])]
        return [ticker for ticker in tickers if ticker and ticker not in excluded]
    constituents, _meta = load_sp500_constituents(config)
    tickers = [normalize_ticker(item.ticker) for item in constituents if normalize_ticker(item.ticker)]
    for ticker in list(controls.get("manual_include") or {}):
        if ticker and ticker not in tickers:
            tickers.append(ticker)
    if include_emerging_seeds:
        inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
        for row in _load_seed_rows(inputs, config):
            ticker = normalize_ticker(row.get("ticker"))
            if ticker and ticker not in tickers:
                tickers.append(ticker)
    return [ticker for ticker in tickers if ticker and ticker not in excluded]


def _broker_config_available() -> bool:
    try:
        from projects.alphahunter.broker.etrade.etrade_config import resolve_etrade_config_path

        resolve_etrade_config_path()
        return True
    except Exception:
        return False


def _build_refresh_router(config: dict[str, Any], provider_mode: str) -> ProviderRouter:
    load_provider_env()
    mode = provider_mode if provider_mode not in {"live", "cache-first"} else "cache-first"
    if mode in {"cache-only", "local-outputs-only"}:
        mode = "cache-only"
    elif not _broker_config_available() or env_status("ALPHAHUNTER_FMP_API_KEY") != "present":
        mode = "yfinance-only" if env_status("ALPHAHUNTER_FMP_API_KEY") != "present" else mode
    router = ProviderRouter(
        config.get("provider_config_file"),
        provider_mode=mode,
        refresh_cache=True,
        max_fmp_calls=config.get("max_fmp_calls") or 50,
    )
    runtime = router.provider_config.setdefault("provider_runtime", {})
    runtime["max_provider_runtime_seconds"] = int(config.get("universe_refresh_runtime_seconds") or DEFAULT_RUNTIME_SECONDS)
    runtime["max_ticker_provider_seconds"] = int(runtime.get("max_ticker_provider_seconds") or 30)
    if "etrade" in router.registry.providers:
        router.registry.providers["etrade"].config["enabled"] = False
    return router


def _canonical_payload(ticker: str, cache_dir: str) -> dict[str, Any]:
    path = resolve_path(cache_dir) / f"canonical_{str(ticker).upper().replace('.', '-')}_all.json"
    if not path.exists():
        return {}
    try:
        import json

        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def refresh_universe_provider_data(
    config: dict[str, Any] | None = None,
    *,
    tickers: list[str] | None = None,
    provider_mode: str = "cache-first",
    period: str = CORE_HISTORY_PERIOD,
    batch_size: int = DEFAULT_BATCH_SIZE,
    throttle_seconds: float = DEFAULT_THROTTLE_SECONDS,
    max_tickers: int = DEFAULT_MAX_TICKERS,
    max_workers: int = DEFAULT_WORKERS,
    router: Any | None = None,
    fetch_ticker: Callable[[str, str], Any] | None = None,
    cache_dir: str | None = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    coverage_fail: float = DEFAULT_COVERAGE_FAIL,
    coverage_warn: float = DEFAULT_COVERAGE_WARN,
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
            active_router = _build_refresh_router(config, provider_mode if live_allowed else "cache-only")
        fetch_ticker = active_router.fetch_ticker

    to_fetch: list[str] = []
    cache_hits = 0
    refreshed: list[str] = []
    failed: list[dict[str, str]] = []
    stale_kept: list[str] = []
    for ticker in universe:
        payload = _canonical_payload(ticker, cache_dir)
        existing, path = load_provider_cache(ticker, cache_dir, prefer_fresh=True, ttl_seconds=ttl_seconds)
        history = existing.get("price_history") if isinstance(existing.get("price_history"), list) else []
        if payload and cache_payload_is_fresh(payload, ttl_seconds=ttl_seconds) and history and len(history) >= 60 and path:
            cache_hits += 1
            refreshed.append(ticker)
            continue
        if not live_allowed:
            if history:
                mark_canonical_cache_stale(ticker, cache_dir, reason="cache_only_stale")
                stale_kept.append(ticker)
            failed.append({"ticker": ticker, "reason": "cache_miss_or_stale_live_disabled"})
            continue
        to_fetch.append(ticker)

    def _fetch_one(ticker: str) -> tuple[str, dict[str, Any] | None, str | None]:
        try:
            data = fetch_ticker(ticker, period)
            payload = data.to_dict() if hasattr(data, "to_dict") else dict(data)
            return ticker, payload, None
        except Exception as exc:
            return ticker, None, f"{type(exc).__name__}: {exc}"

    fetched = 0
    workers = 1 if fetch_ticker is not None and max_workers <= 1 else max(1, int(max_workers))
    if to_fetch:
        if workers == 1 or len(to_fetch) == 1:
            results = [_fetch_one(ticker) for ticker in to_fetch]
        else:
            results = []
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(_fetch_one, ticker): ticker for ticker in to_fetch}
                for future in as_completed(futures):
                    results.append(future.result())
        for index, (ticker, payload, error) in enumerate(results, start=1):
            if payload and (payload.get("price_history") or payload.get("latest_price") is not None):
                write_canonical_provider_cache(ticker, payload, cache_dir)
                fetched += 1
                refreshed.append(ticker)
            else:
                existing, path = load_provider_cache(ticker, cache_dir, prefer_fresh=False)
                if path and existing.get("price_history"):
                    mark_canonical_cache_stale(ticker, cache_dir, reason=error or "refresh_failed")
                    stale_kept.append(ticker)
                failed.append({"ticker": ticker, "reason": error or "empty provider response"})
            if throttle_seconds and index % max(1, int(batch_size)) == 0:
                time.sleep(float(throttle_seconds))

    if active_router is not None and hasattr(active_router, "write_provider_logs"):
        try:
            active_router.write_provider_logs("projects/alphahunter/output/nightly")
        except Exception:
            pass

    usable = 0
    for ticker in universe:
        data, path = load_provider_cache(ticker, cache_dir, prefer_fresh=True)
        history = data.get("price_history") if isinstance(data.get("price_history"), list) else []
        if path and history and not data.get("stale"):
            usable += 1
    requested = len(universe)
    coverage = (usable / requested) if requested else 0.0
    warnings: list[str] = []
    status = "ok"
    if requested and coverage < float(coverage_fail):
        status = "failed"
        warnings.append(f"Provider refresh coverage {coverage:.1%} is below the {float(coverage_fail):.0%} minimum.")
    elif requested and coverage < float(coverage_warn):
        status = "warning"
        warnings.append(f"Provider refresh coverage {coverage:.1%} is below the {float(coverage_warn):.0%} warning threshold.")
    return {
        "requested": requested,
        "refreshed": len(refreshed),
        "fetched": fetched,
        "cache_hits": cache_hits,
        "failed": failed,
        "failed_count": len(failed),
        "stale_kept": stale_kept,
        "usable": usable,
        "coverage": round(coverage, 4),
        "coverage_status": status,
        "warnings": warnings,
        "period": period,
        "provider_mode": provider_mode,
        "cache_dir": str(resolve_path(cache_dir)),
        "live_allowed": live_allowed,
        "max_workers": workers,
        "ttl_seconds": ttl_seconds,
        "watchlist_restricted": bool(load_watchlist_controls(config).get("watchlist_restricted")),
    }
