"""Small provider router for sentiment inputs."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path("projects/alphahunter/output/cache/sentiment")
PROVIDER_CACHE = Path("projects/alphahunter/output/nightly/provider_cache")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def market_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def fetch_history(symbol: str, *, provider_mode: str = "live", period: str = "1y") -> dict[str, Any]:
    clean = str(symbol or "").upper().strip()
    if not clean:
        return {"symbol": clean, "provider": "unavailable", "freshness": "unavailable", "closes": [], "warnings": ["missing_symbol"]}
    cached = _provider_cache_history(clean)
    if cached and provider_mode in {"cache-only", "local-outputs-only", "latest-only"}:
        return cached
    if provider_mode not in {"cache-only", "local-outputs-only", "latest-only"}:
        live = _yfinance_history(clean, period=period)
        if live.get("closes"):
            _write_cache(clean, live)
            return live
    return cached or {"symbol": clean, "provider": "unavailable", "freshness": "unavailable", "closes": [], "warnings": ["history_unavailable"]}


def _yfinance_history(symbol: str, *, period: str) -> dict[str, Any]:
    try:
        import yfinance as yf  # type: ignore
    except Exception as exc:
        return {"symbol": symbol, "provider": "yfinance", "freshness": "unavailable", "closes": [], "warnings": [f"yfinance_unavailable:{type(exc).__name__}"]}
    try:
        hist = yf.Ticker(symbol).history(period=period, auto_adjust=True)
        closes = [float(value) for value in hist["Close"].dropna().tolist()]
        volumes = [float(value) for value in hist["Volume"].dropna().tolist()] if "Volume" in hist else []
        last_index = hist.index[-1] if len(hist.index) else None
        last_bar = str(getattr(last_index, "date", lambda: "")()) if last_index is not None else None
        return {
            "symbol": symbol,
            "provider": "yfinance",
            "freshness": _freshness(last_bar),
            "last_bar_date": last_bar,
            "last_price": closes[-1] if closes else None,
            "closes": closes,
            "volumes": volumes,
            "fetched_at": now_utc(),
            "warnings": [],
        }
    except Exception as exc:
        return {"symbol": symbol, "provider": "yfinance", "freshness": "unavailable", "closes": [], "warnings": [f"history_fetch_failed:{type(exc).__name__}"]}


def _provider_cache_history(symbol: str) -> dict[str, Any] | None:
    for prefix in ("yfinance", "fmp"):
        path = PROVIDER_CACHE / f"{prefix}_{symbol}_all_1y.json"
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        closes = _extract_closes(data)
        if closes:
            return {
                "symbol": symbol,
                "provider": f"{prefix}_local_cache",
                "freshness": "fresh_cache",
                "last_price": closes[-1],
                "closes": closes,
                "volumes": [],
                "fetched_at": data.get("fetched_at"),
                "warnings": [],
            }
    cache_path = CACHE_DIR / f"{symbol}.json"
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if data.get("closes"):
                data["provider"] = str(data.get("provider") or "sentiment_cache")
                data["freshness"] = _cache_freshness(data.get("fetched_at"))
                return data
        except Exception:
            return None
    return None


def _extract_closes(data: Any) -> list[float]:
    rows: list[Any] = []
    if isinstance(data, dict):
        for key in ("history", "prices", "data", "rows"):
            if isinstance(data.get(key), list):
                rows = data[key]
                break
        if not rows and isinstance(data.get("chart"), dict):
            rows = data["chart"].get("result", [])
    elif isinstance(data, list):
        rows = data
    closes: list[float] = []
    for row in rows:
        if isinstance(row, dict):
            value = row.get("close") or row.get("Close") or row.get("adjClose") or row.get("regularMarketPrice")
            try:
                closes.append(float(value))
            except (TypeError, ValueError):
                pass
    return closes


def _write_cache(symbol: str, payload: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = {key: value for key, value in payload.items() if key != "volumes" or len(value or []) <= 260}
    try:
        (CACHE_DIR / f"{symbol}.json").write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except Exception:
        pass


def _cache_freshness(fetched_at: Any) -> str:
    try:
        ts = datetime.fromisoformat(str(fetched_at).replace("Z", "+00:00"))
    except Exception:
        return "stale_cache"
    age = datetime.now(timezone.utc) - ts
    if age <= timedelta(minutes=15):
        return "fresh_cache"
    if age <= timedelta(hours=4):
        return "stale_cache"
    return "stale"


def _freshness(last_bar_date: str | None) -> str:
    if not last_bar_date:
        return "unknown"
    try:
        last = datetime.fromisoformat(str(last_bar_date)).date()
    except Exception:
        return "unknown"
    age_days = (datetime.now(timezone.utc).date() - last).days
    if age_days <= 3:
        return "fresh"
    if age_days <= 7:
        return "stale_cache"
    return "stale"
