"""Point-in-time continuous prices: traded latest price, adjusted only through as_of."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def actions_path(cache_dir: Path, ticker: str) -> Path:
    return cache_dir / "actions" / f"{ticker.upper()}.json"


def load_actions(cache_dir: Path, ticker: str) -> dict[str, Any]:
    path = actions_path(cache_dir, ticker)
    if not path.exists():
        return {"splits": [], "dividends": []}
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_and_cache_actions(cache_dir: Path, tickers: list[str]) -> dict[str, Any]:
    actions_dir = cache_dir / "actions"
    actions_dir.mkdir(parents=True, exist_ok=True)
    fetched = 0
    skipped = 0
    failed: list[str] = []
    import yfinance as yf

    for ticker in tickers:
        path = actions_path(cache_dir, ticker)
        if path.exists():
            skipped += 1
            continue
        try:
            handle = yf.Ticker(str(ticker).upper().replace(".", "-"))
            splits = []
            dividends = []
            if handle.splits is not None:
                for index, value in handle.splits.items():
                    ratio = float(value)
                    if ratio and ratio != 1.0:
                        splits.append({"date": str(getattr(index, "date", lambda: index)())[:10], "ratio": ratio})
            if handle.dividends is not None:
                for index, value in handle.dividends.items():
                    amount = float(value)
                    if amount:
                        dividends.append({"date": str(getattr(index, "date", lambda: index)())[:10], "amount": amount})
            path.write_text(json.dumps({"ticker": ticker, "splits": splits, "dividends": dividends}) + "\n", encoding="utf-8")
            fetched += 1
        except Exception:
            failed.append(ticker)
    return {"fetched": fetched, "skipped": skipped, "failed": failed}


def restore_yahoo_series(history: list[dict[str, Any]], splits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Undo a prior full-history unadjust so Yahoo's continuous split-adjusted Close is recovered."""
    restored = []
    for row in history:
        item = dict(row)
        factor = 1.0
        bar_date = str(item.get("date") or "")[:10]
        for event in splits:
            if str(event.get("date") or "") > bar_date and event.get("ratio"):
                factor *= float(event["ratio"])
        if factor != 1.0:
            for key in ("open", "high", "low", "close", "adjusted_close"):
                if item.get(key) is not None:
                    item[key] = float(item[key]) / factor
            if item.get("volume") is not None:
                item["volume"] = float(item["volume"]) * factor
        restored.append(item)
    return restored


def pit_history(
    history: list[dict[str, Any]],
    *,
    as_of: str,
    splits: list[dict[str, Any]] | None = None,
    dividends: list[dict[str, Any]] | None = None,
    already_unadjusted: bool = False,
) -> list[dict[str, Any]]:
    """Return a continuous series as of as_of whose latest close is the traded price."""
    splits = splits or []
    dividends = dividends or []
    yahoo = restore_yahoo_series(history, splits) if already_unadjusted else [dict(row) for row in history]
    future_split_factor = 1.0
    for event in splits:
        if str(event.get("date") or "") > as_of and event.get("ratio"):
            future_split_factor *= float(event["ratio"])
    rows = []
    for row in yahoo:
        bar_date = str(row.get("date") or "")[:10]
        if bar_date > as_of:
            continue
        item = dict(row)
        for key in ("open", "high", "low", "close"):
            if item.get(key) is not None:
                item[key] = float(item[key]) * future_split_factor
        if item.get("volume") is not None and future_split_factor:
            item["volume"] = float(item["volume"]) / future_split_factor
        traded_close = item.get("close")
        # Dividend-adjust only payments after this bar and on or before as_of.
        div_factor = 1.0
        for event in dividends:
            event_date = str(event.get("date") or "")[:10]
            if bar_date < event_date <= as_of and traded_close:
                amount = float(event.get("amount") or 0) * future_split_factor
                if traded_close:
                    div_factor *= max(0.0, 1.0 - amount / float(traded_close))
        item["adjusted_close"] = None if traded_close is None else float(traded_close) * div_factor
        item["traded_close"] = traded_close
        rows.append(item)
    return rows


def traded_price_on(history: list[dict[str, Any]], as_of: str) -> float | None:
    for row in reversed(history):
        if str(row.get("date") or "")[:10] <= as_of:
            value = row.get("traded_close")
            if value is None:
                value = row.get("close")
            return None if value is None else float(value)
    return None
