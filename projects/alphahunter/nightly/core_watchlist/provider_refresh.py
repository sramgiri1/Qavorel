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
DEFAULT_WORKERS = 3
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
    from ..daily_bar_freshness import SANITIZE_STATS, reset_sanitize_stats

    reset_sanitize_stats()
    config = config or {}
    cache_dir = cache_dir or (config.get("input_files") or {}).get("provider_cache_dir") or "projects/alphahunter/output/nightly/provider_cache"
    resolve_path(cache_dir).mkdir(parents=True, exist_ok=True)
    universe = tickers or collect_refresh_tickers(config)
    universe = universe[: max(0, int(max_tickers))]
    live_allowed = provider_mode not in {"cache-only", "local-outputs-only"}
    active_router = router
    injected_fetch = fetch_ticker is not None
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

    batched_history = {}
    if to_fetch and live_allowed and not injected_fetch:
        batched_history = _batch_download_history(to_fetch, period, batch_size=batch_size)

    def _fetch_one(ticker: str) -> tuple[str, dict[str, Any] | None, str | None]:
        last_error = None
        history = batched_history.get(ticker) or []
        if history and not injected_fetch:
            payload = {
                "ticker": ticker,
                "price_history": history,
                "latest_price": history[-1].get("adjusted_close") or history[-1].get("close"),
                "primary_provider": "yfinance_batch",
            }
            for attempt in range(4):
                try:
                    payload.update(_fetch_fundamentals_only(ticker))
                    return ticker, payload, None
                except Exception as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    if not _is_rate_limit(exc, router=active_router, ticker=ticker) or attempt == 3:
                        break
                    time.sleep(1.5 * (2 ** attempt))
            return ticker, payload, None
        for attempt in range(4):
            try:
                data = fetch_ticker(ticker, period)
                payload = data.to_dict() if hasattr(data, "to_dict") else dict(data)
                return ticker, payload, None
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if not _is_rate_limit(exc, router=active_router, ticker=ticker) or attempt == 3:
                    break
                time.sleep(1.5 * (2 ** attempt))
        return ticker, None, last_error

    fetched = 0
    workers = 1 if injected_fetch and max_workers <= 1 else max(1, min(int(max_workers), 4))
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
    sp500_tickers = set()
    try:
        constituents, _meta = load_sp500_constituents(config)
        sp500_tickers = {normalize_ticker(item.ticker) for item in constituents}
    except Exception:
        sp500_tickers = set()
    coverage_by_universe = {
        "sp500": {"requested": 0, "usable": 0},
        "emerging": {"requested": 0, "usable": 0},
    }
    for ticker in universe:
        bucket = "sp500" if ticker in sp500_tickers else "emerging"
        coverage_by_universe[bucket]["requested"] += 1
        data, path = load_provider_cache(ticker, cache_dir, prefer_fresh=True)
        history = data.get("price_history") if isinstance(data.get("price_history"), list) else []
        if path and history and not data.get("stale"):
            usable += 1
            coverage_by_universe[bucket]["usable"] += 1
    for bucket, stats in coverage_by_universe.items():
        requested_bucket = stats["requested"]
        stats["coverage"] = round((stats["usable"] / requested_bucket), 4) if requested_bucket else 0.0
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
    for bucket, stats in coverage_by_universe.items():
        if stats["requested"] and stats["coverage"] < float(coverage_warn):
            warnings.append(f"{bucket} coverage {stats['coverage']:.1%} ({stats['usable']}/{stats['requested']}).")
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
        "coverage_by_universe": coverage_by_universe,
        "coverage_status": status,
        "warnings": warnings,
        "period": period,
        "provider_mode": provider_mode,
        "cache_dir": str(resolve_path(cache_dir)),
        "live_allowed": live_allowed,
        "max_workers": workers,
        "ttl_seconds": ttl_seconds,
        "watchlist_restricted": bool(load_watchlist_controls(config).get("watchlist_restricted")),
        "repaired_latest_bars": SANITIZE_STATS.get("repaired_latest_bars", 0),
        "dropped_latest_bars": SANITIZE_STATS.get("dropped_latest_bars", 0),
    }


def _is_rate_limit(exc: Exception, *, router: Any | None = None, ticker: str | None = None) -> bool:
    parts = [type(exc).__name__, str(exc), str(getattr(exc, "__cause__", "") or ""), str(getattr(exc, "__context__", "") or "")]
    if router is not None and ticker:
        for item in getattr(router, "failures", []) or []:
            if item.get("ticker") == ticker:
                parts.extend([str(item.get("error_type") or ""), str(item.get("error_message_sanitized") or "")])
    text = " ".join(parts).lower()
    return "ratelimit" in text or "rate limit" in text or "too many requests" in text or "429" in text


def _fetch_fundamentals_only(ticker: str) -> dict[str, Any]:
    import yfinance as yf

    info = dict(yf.Ticker(ticker).info or {})
    debt_to_equity = _num(info.get("debtToEquity"))
    return {
        "company_name": info.get("longName") or info.get("shortName") or ticker,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "market_cap": _num(info.get("marketCap")),
        "shares_outstanding": _num(info.get("sharesOutstanding")),
        "average_volume": _num(info.get("averageVolume")),
        "revenue_growth": _num(info.get("revenueGrowth")),
        "earnings_growth": _num(info.get("earningsGrowth")),
        "gross_margin": _num(info.get("grossMargins")),
        "operating_margin": _num(info.get("operatingMargins")),
        "profit_margin": _num(info.get("profitMargins")),
        "free_cash_flow": _num(info.get("freeCashflow")),
        "free_cash_flow_ttm": _num(info.get("freeCashflow")),
        "total_debt": _num(info.get("totalDebt")),
        "total_cash": _num(info.get("totalCash")),
        "debt_to_equity": debt_to_equity / 100 if debt_to_equity and debt_to_equity > 10 else debt_to_equity,
        "return_on_equity": _num(info.get("returnOnEquity")),
    }


def _batch_download_history(tickers: list[str], period: str, *, batch_size: int = 40) -> dict[str, list[dict[str, Any]]]:
    try:
        import yfinance as yf
    except Exception:
        return {}
    from ..daily_bar_freshness import sanitize_price_history

    output: dict[str, list[dict[str, Any]]] = {}
    for start in range(0, len(tickers), max(1, int(batch_size))):
        batch = tickers[start : start + max(1, int(batch_size))]
        try:
            frame = yf.download(
                batch,
                period=period,
                group_by="ticker",
                auto_adjust=False,
                threads=False,
                progress=False,
            )
        except Exception:
            time.sleep(2)
            continue
        if frame is None or getattr(frame, "empty", True):
            time.sleep(1)
            continue
        for ticker in batch:
            try:
                ticker_frame = frame[ticker] if len(batch) > 1 else frame
            except Exception:
                continue
            if ticker_frame is None or getattr(ticker_frame, "empty", True):
                continue
            rows = []
            for index, row in ticker_frame.iterrows():
                rows.append(
                    {
                        "date": str(getattr(index, "date", lambda: index)()),
                        "open": _num(row.get("Open")),
                        "high": _num(row.get("High")),
                        "low": _num(row.get("Low")),
                        "close": _num(row.get("Close")),
                        "adjusted_close": _num(row.get("Adj Close")) or _num(row.get("Close")),
                        "volume": _num(row.get("Volume")),
                    }
                )
            cleaned = sanitize_price_history(rows)
            if cleaned:
                output[ticker] = cleaned
        time.sleep(0.4)
    return output


def _num(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        number = float(value)
        return None if number != number else number
    except (TypeError, ValueError):
        return None
