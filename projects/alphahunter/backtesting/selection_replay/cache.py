"""Fetch-once history cache for the selection replay."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import NIGHTLY_DIR
from projects.alphahunter.nightly.core_watchlist.sp500_constituents import BUNDLED_SP500_PATH


DEFAULT_CACHE_DIR = Path("projects/alphahunter/output/backtests/selection_replay/cache")


def universe_tickers() -> dict[str, list[str]]:
    sp500 = []
    payload = json.loads(BUNDLED_SP500_PATH.read_text(encoding="utf-8"))
    for row in payload.get("constituents", []):
        ticker = str(row.get("symbol") or row.get("ticker") or "").upper()
        if ticker:
            sp500.append(ticker)
    seeds: list[str] = []
    seen = set(sp500)
    for name in ("universe_seed.csv", "expanded_universe_seed.csv"):
        path = NIGHTLY_DIR / "config" / name
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                ticker = str(row.get("ticker") or "").upper()
                if ticker and ticker not in seen:
                    seeds.append(ticker)
                    seen.add(ticker)
    return {"sp500": sp500, "emerging_seeds": seeds, "all": ["SPY", *sp500, *seeds]}


def cache_path(cache_dir: Path, ticker: str) -> Path:
    return cache_dir / f"{ticker.upper()}.json"


def load_cached_history(cache_dir: Path, ticker: str) -> dict[str, Any]:
    path = cache_path(cache_dir, ticker)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_and_cache_history(
    *,
    cache_dir: Path | None = None,
    period: str = "10y",
    tickers: list[str] | None = None,
    batch_size: int = 40,
) -> dict[str, Any]:
    cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    universe = universe_tickers()
    wanted = tickers or universe["all"]
    missing = [ticker for ticker in wanted if not cache_path(cache_dir, ticker).exists()]
    fetched = 0
    failed: list[str] = []
    if missing:
        import yfinance as yf

        for start in range(0, len(missing), batch_size):
            batch = missing[start : start + batch_size]
            yf_batch = [_yf_symbol(ticker) for ticker in batch]
            try:
                frame = yf.download(
                    yf_batch,
                    period=period,
                    auto_adjust=False,
                    group_by="ticker",
                    threads=True,
                    progress=False,
                )
            except Exception:
                frame = None
            for ticker in batch:
                history = _history_from_download(frame, _yf_symbol(ticker), yf_batch)
                meta = _ticker_meta(ticker)
                if not history:
                    failed.append(ticker)
                    continue
                history = unadjust_history_for_splits(ticker, history)
                payload = {
                    "ticker": ticker,
                    "fetched_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                    "period": period,
                    "company_name": meta.get("company_name") or ticker,
                    "sector": meta.get("sector") or "Unknown",
                    "industry": meta.get("industry") or "",
                    "market_cap": meta.get("market_cap"),
                    "split_unadjusted": True,
                    "price_history": history,
                }
                cache_path(cache_dir, ticker).write_text(json.dumps(payload) + "\n", encoding="utf-8")
                fetched += 1
    return {
        "cache_dir": str(cache_dir),
        "requested": len(wanted),
        "already_cached": len(wanted) - len(missing),
        "fetched": fetched,
        "failed": failed,
        "universe": {key: len(value) for key, value in universe.items()},
    }


def _history_from_download(frame: Any, ticker: str, batch: list[str]) -> list[dict[str, Any]]:
    if frame is None or getattr(frame, "empty", True):
        return _single_ticker_history(ticker)
    try:
        if len(batch) == 1:
            subset = frame
        else:
            subset = frame[ticker]
    except Exception:
        return _single_ticker_history(ticker)
    rows = []
    for index, row in subset.iterrows():
        close = _number(row.get("Close"))
        if close is None:
            continue
        rows.append(
            {
                "date": str(getattr(index, "date", lambda: index)())[:10],
                "open": _number(row.get("Open")),
                "high": _number(row.get("High")),
                "low": _number(row.get("Low")),
                "close": close,
                "adjusted_close": _number(row.get("Adj Close")) or close,
                "volume": _number(row.get("Volume")),
            }
        )
    return rows or _single_ticker_history(ticker)


def unadjust_cached_histories(cache_dir: Path | None = None) -> dict[str, Any]:
    cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR)
    updated = 0
    skipped = 0
    failed: list[str] = []
    for path in sorted(cache_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            failed.append(path.stem)
            continue
        if payload.get("split_unadjusted"):
            skipped += 1
            continue
        ticker = str(payload.get("ticker") or path.stem).upper()
        history = payload.get("price_history") or []
        payload["price_history"] = unadjust_history_for_splits(ticker, history)
        payload["split_unadjusted"] = True
        path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        updated += 1
    return {"updated": updated, "skipped": skipped, "failed": failed}


def unadjust_history_for_splits(ticker: str, history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    splits = _split_events(ticker)
    if not splits:
        return history
    rewritten = []
    for row in history:
        factor = 1.0
        bar_date = str(row.get("date") or "")[:10]
        for split_date, ratio in splits:
            if split_date > bar_date and ratio:
                factor *= float(ratio)
        item = dict(row)
        if factor != 1.0:
            for key in ("open", "high", "low", "close", "adjusted_close"):
                if item.get(key) is not None:
                    item[key] = float(item[key]) * factor
            if item.get("volume") is not None:
                item["volume"] = float(item["volume"]) / factor
        rewritten.append(item)
    return rewritten


def _split_events(ticker: str) -> list[tuple[str, float]]:
    try:
        import yfinance as yf

        splits = yf.Ticker(_yf_symbol(ticker)).splits
    except Exception:
        return []
    events = []
    if splits is None:
        return []
    for index, value in splits.items():
        try:
            ratio = float(value)
        except (TypeError, ValueError):
            continue
        if ratio and ratio != 1.0:
            events.append((str(getattr(index, "date", lambda: index)())[:10], ratio))
    return events


def _yf_symbol(ticker: str) -> str:
    return str(ticker or "").upper().replace(".", "-")


def _single_ticker_history(ticker: str) -> list[dict[str, Any]]:
    try:
        import yfinance as yf

        history_df = yf.Ticker(_yf_symbol(ticker)).history(period="10y", auto_adjust=False)
    except Exception:
        return []
    if history_df is None or history_df.empty:
        return []
    rows = []
    for index, row in history_df.iterrows():
        close = _number(row.get("Close"))
        if close is None:
            continue
        rows.append(
            {
                "date": str(getattr(index, "date", lambda: index)())[:10],
                "open": _number(row.get("Open")),
                "high": _number(row.get("High")),
                "low": _number(row.get("Low")),
                "close": close,
                "adjusted_close": _number(row.get("Adj Close")) or close,
                "volume": _number(row.get("Volume")),
            }
        )
    return rows


def _ticker_meta(ticker: str) -> dict[str, Any]:
    payload = json.loads(BUNDLED_SP500_PATH.read_text(encoding="utf-8"))
    for row in payload.get("constituents", []):
        symbol = str(row.get("symbol") or row.get("ticker") or "").upper()
        if symbol == ticker:
            return {
                "company_name": row.get("name") or row.get("company_name") or ticker,
                "sector": row.get("sector") or "Unknown",
                "industry": row.get("industry") or "",
                "market_cap": None,
            }
    return {"company_name": ticker, "sector": "Unknown", "industry": "", "market_cap": None}


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number
