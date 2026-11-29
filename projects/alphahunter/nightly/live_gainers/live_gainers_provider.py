"""Provider access for live market gainers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import resolve_path
from projects.alphahunter.providers.etrade_market_data_provider import ETradeMarketDataProvider, quote_snapshot_rows_for_yahoo_style


def fetch_etrade_computed_quotes(
    tickers: list[str],
    *,
    provider_mode: str = "live",
    provider_config: dict[str, Any] | None = None,
    max_quote_calls: int | None = None,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    warnings: list[str] = []
    if not tickers:
        return [], warnings, {"provider_source": "etrade_computed_quotes", "provider_calls_made": 0}
    provider = ETradeMarketDataProvider(provider_config or {})
    if not provider.is_available:
        preflight = provider.preflight()
        return [], list(preflight.get("warnings", [])) + list(preflight.get("errors", [])), {"provider_source": "etrade_computed_quotes", "provider_calls_made": 0, "available": False}
    payload = provider.fetch_quotes(
        tickers,
        provider_mode=provider_mode,
        max_calls=max_quote_calls,
    )
    snapshots = []
    for item in payload.get("snapshots", []):
        try:
            from projects.alphahunter.providers.etrade_market_data_provider import EtradeQuoteSnapshot

            snapshots.append(EtradeQuoteSnapshot(**item))
        except Exception:
            continue
    rows = quote_snapshot_rows_for_yahoo_style(snapshots)
    diagnostics = payload.get("usage", {}) if isinstance(payload.get("usage"), dict) else {}
    return rows, warnings + list(payload.get("warnings", [])), diagnostics


def fetch_yfinance_day_gainers(*, count: int = 25) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    try:
        import yfinance as yf
        payload = yf.screen("day_gainers", count=count)
    except Exception as exc:
        return [], [f"yfinance day_gainers unavailable: {type(exc).__name__}: {exc}"]
    quotes = _extract_quotes(payload)
    if not quotes:
        warnings.append("yfinance day_gainers returned no quote rows")
    return quotes, warnings


def fetch_yfinance_seed_quotes(tickers: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    rows: list[dict[str, Any]] = []
    if not tickers:
        return rows, warnings
    try:
        import yfinance as yf
    except Exception as exc:
        return rows, [f"yfinance seed quote unavailable: {type(exc).__name__}: {exc}"]
    for ticker in tickers:
        try:
            yf_ticker = yf.Ticker(ticker)
            info = dict(getattr(yf_ticker, "fast_info", {}) or {})
            try:
                profile = dict(yf_ticker.info or {})
            except Exception:
                profile = {}
            history = yf_ticker.history(period="5d", auto_adjust=False)
            row = {"symbol": ticker, **profile}
            if info:
                row.update(
                    {
                        "regularMarketPrice": info.get("lastPrice") or info.get("last_price"),
                        "regularMarketPreviousClose": info.get("previousClose") or info.get("previous_close"),
                        "regularMarketOpen": info.get("open"),
                        "regularMarketDayHigh": info.get("dayHigh") or info.get("day_high"),
                        "regularMarketDayLow": info.get("dayLow") or info.get("day_low"),
                        "regularMarketVolume": info.get("lastVolume") or info.get("last_volume"),
                    }
                )
            if history is not None and not history.empty:
                latest = history.iloc[-1]
                previous = history.iloc[-2] if len(history.index) >= 2 else None
                row.setdefault("regularMarketPrice", _number(latest.get("Close")))
                if previous is not None:
                    row.setdefault("regularMarketPreviousClose", _number(previous.get("Close")))
                row.setdefault("regularMarketOpen", _number(latest.get("Open")))
                row.setdefault("regularMarketDayHigh", _number(latest.get("High")))
                row.setdefault("regularMarketDayLow", _number(latest.get("Low")))
                row.setdefault("regularMarketVolume", _number(latest.get("Volume")))
            rows.append(row)
        except Exception as exc:
            warnings.append(f"{ticker}: yfinance seed quote failed: {type(exc).__name__}")
    return rows, warnings


def load_local_provider_cache_gainers(*, cache_dir: str = "projects/alphahunter/output/nightly/provider_cache", limit: int = 100) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    rows: list[dict[str, Any]] = []
    root = resolve_path(cache_dir)
    if not root.exists():
        return rows, [f"provider cache missing: {root}"]
    for path in sorted(Path(root).glob("yfinance_*_all_1y.json"))[:limit]:
        try:
            payload = _read_json(path)
            data = payload.get("data", payload) if isinstance(payload, dict) else {}
            history = data.get("price_history", []) if isinstance(data, dict) and isinstance(data.get("price_history"), list) else []
            if len(history) < 2:
                continue
            latest = history[-1]
            previous = history[-2]
            ticker = str(payload.get("ticker") or path.name.split("_")[1]).upper()
            rows.append(
                {
                    "symbol": ticker,
                    "shortName": data.get("company_name") or ticker,
                    "sector": data.get("sector"),
                    "industry": data.get("industry"),
                    "regularMarketPrice": latest.get("adjusted_close") or latest.get("close"),
                    "regularMarketPreviousClose": previous.get("adjusted_close") or previous.get("close"),
                    "regularMarketVolume": latest.get("volume"),
                    "averageVolume": _average([item.get("volume") for item in history[-21:-1]]),
                    "regularMarketDayHigh": latest.get("high"),
                    "regularMarketDayLow": latest.get("low"),
                    "regularMarketOpen": latest.get("open"),
                    "provider_timestamp": payload.get("fetched_at"),
                }
            )
        except Exception as exc:
            warnings.append(f"{path.name}: cache row skipped: {type(exc).__name__}")
    return rows, warnings


def _extract_quotes(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        for key in ("quotes", "finance", "data", "results"):
            value = payload.get(key)
            if isinstance(value, dict) and isinstance(value.get("result"), list):
                return [item for item in value["result"] if isinstance(item, dict)]
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        if isinstance(payload.get("result"), list):
            return [item for item in payload["result"] if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def _read_json(path: Path) -> dict[str, Any]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _average(values: list[Any]) -> float | None:
    nums = [_number(value) for value in values]
    nums = [value for value in nums if value is not None and value > 0]
    return sum(nums) / len(nums) if nums else None
