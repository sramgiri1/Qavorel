"""Custom watchlist, include, and exclusion controls for ticker selection."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Iterable

from ..config import resolve_path

DEFAULT_MANUAL_INCLUDE = "projects/alphahunter/nightly/config/manual_include.csv"
DEFAULT_MANUAL_EXCLUDE = "projects/alphahunter/nightly/config/manual_exclude.csv"
DEFAULT_PERSISTENT_EXCLUSIONS = "projects/alphahunter/nightly/config/persistent_exclusions.csv"
EXAMPLE_INCLUDE_NOTE = "example only"


def normalize_ticker(ticker: Any) -> str:
    return re.sub(r"\s+", "", str(ticker or "").strip().upper().replace(".", "-"))


def parse_watchlist_tickers(value: str | Iterable[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = re.split(r"[,\s]+", value)
    else:
        parts = [str(item) for item in value]
    seen: list[str] = []
    for part in parts:
        ticker = normalize_ticker(part)
        if ticker and ticker not in seen:
            seen.append(ticker)
    return seen


def load_watchlist_file(path_value: str | Path | None) -> list[str]:
    if not path_value:
        return []
    path = resolve_path(path_value)
    if not path.exists():
        raise FileNotFoundError(f"Watchlist file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".csv":
        tickers: list[str] = []
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames and any(name and name.lower() == "ticker" for name in reader.fieldnames):
                for row in reader:
                    ticker = normalize_ticker(row.get("ticker") or row.get("Ticker"))
                    if ticker:
                        tickers.append(ticker)
                return parse_watchlist_tickers(tickers)
        return parse_watchlist_tickers(text.replace("\n", ","))
    return parse_watchlist_tickers(text.replace("\n", ","))


def load_csv_ticker_map(path_value: str | Path | None, *, skip_examples: bool = False) -> dict[str, dict[str, str]]:
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    output: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            ticker = normalize_ticker(row.get("ticker", ""))
            if not ticker:
                continue
            notes = str(row.get("notes") or "")
            if skip_examples and EXAMPLE_INCLUDE_NOTE in notes.lower():
                continue
            output[ticker] = {str(key): str(value or "") for key, value in row.items()}
    return output


def load_watchlist_controls(config: dict[str, Any] | None = None) -> dict[str, Any]:
    config = config or {}
    inputs = config.get("input_files", {}) if isinstance(config.get("input_files"), dict) else {}
    include_path = inputs.get("manual_include_csv") or config.get("manual_include_csv") or DEFAULT_MANUAL_INCLUDE
    exclude_path = inputs.get("manual_exclude_csv") or config.get("manual_exclude_csv") or DEFAULT_MANUAL_EXCLUDE
    persistent_path = inputs.get("persistent_exclusions_csv") or config.get("persistent_exclusions_csv") or DEFAULT_PERSISTENT_EXCLUSIONS
    watchlist = parse_watchlist_tickers(config.get("watchlist") or config.get("_watchlist"))
    watchlist_file = config.get("watchlist_file") or config.get("_watchlist_file")
    if watchlist_file:
        for ticker in load_watchlist_file(watchlist_file):
            if ticker not in watchlist:
                watchlist.append(ticker)
    manual_include = load_csv_ticker_map(include_path, skip_examples=True)
    manual_exclude = load_csv_ticker_map(exclude_path)
    persistent = load_csv_ticker_map(persistent_path)
    excluded = set(manual_exclude) | set(persistent)
    return {
        "watchlist": watchlist,
        "watchlist_restricted": bool(watchlist),
        "manual_include": manual_include,
        "manual_exclude": manual_exclude,
        "persistent_exclusions": persistent,
        "excluded_tickers": sorted(excluded),
        "paths": {
            "manual_include_csv": str(resolve_path(include_path)),
            "manual_exclude_csv": str(resolve_path(exclude_path)),
            "persistent_exclusions_csv": str(resolve_path(persistent_path)),
            "watchlist_file": str(resolve_path(watchlist_file)) if watchlist_file else None,
        },
    }


def ticker_is_excluded(ticker: str, controls: dict[str, Any]) -> str | None:
    symbol = normalize_ticker(ticker)
    if symbol in (controls.get("manual_exclude") or {}):
        return "manual_exclude"
    if symbol in (controls.get("persistent_exclusions") or {}):
        return "persistent_exclusion"
    return None


def ticker_allowed_by_watchlist(ticker: str, controls: dict[str, Any]) -> bool:
    if not controls.get("watchlist_restricted"):
        return True
    return normalize_ticker(ticker) in set(controls.get("watchlist") or [])


def apply_watchlist_controls(
    tickers: Iterable[str],
    controls: dict[str, Any],
    *,
    include_manual: bool = True,
) -> tuple[list[str], list[dict[str, str]]]:
    selected: list[str] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()
    universe = [normalize_ticker(item) for item in tickers if normalize_ticker(item)]
    if include_manual:
        for ticker in controls.get("manual_include") or {}:
            if ticker not in universe:
                universe.append(ticker)
    if controls.get("watchlist_restricted"):
        allowed = set(controls.get("watchlist") or [])
        for ticker in universe:
            if ticker not in allowed:
                rejected.append({"ticker": ticker, "reason": "outside_custom_watchlist"})
        universe = [ticker for ticker in (controls.get("watchlist") or [])]
        for ticker in controls.get("manual_include") or {}:
            if ticker in allowed and ticker not in universe:
                universe.append(ticker)
    for ticker in universe:
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        reason = ticker_is_excluded(ticker, controls)
        if reason:
            rejected.append({"ticker": ticker, "reason": reason})
            continue
        selected.append(ticker)
    return selected, rejected


def filter_rows_by_controls(rows: list[dict[str, Any]], controls: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    kept: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for row in rows:
        ticker = normalize_ticker(row.get("ticker") or row.get("symbol"))
        if not ticker:
            continue
        reason = ticker_is_excluded(ticker, controls)
        if reason:
            rejected.append({"ticker": ticker, "reason": reason})
            continue
        if not ticker_allowed_by_watchlist(ticker, controls):
            rejected.append({"ticker": ticker, "reason": "outside_custom_watchlist"})
            continue
        kept.append(row)
    return kept, rejected
