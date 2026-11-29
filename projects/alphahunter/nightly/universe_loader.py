"""Universe CSV loading for the AlphaHunter nightly scanner MVP."""

from __future__ import annotations

import csv
from pathlib import Path

try:
    from .config import resolve_path
    from .types import UniverseTicker
except ImportError:  # pragma: no cover - direct script fallback
    from config import resolve_path
    from types import UniverseTicker


def load_universe(universe_file: str | Path, max_tickers: int | None = None) -> list[UniverseTicker]:
    path = resolve_path(universe_file)
    tickers: list[UniverseTicker] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if "ticker" not in (reader.fieldnames or []):
            raise ValueError("universe seed CSV must include a ticker column")
        for row in reader:
            ticker = (row.get("ticker") or "").strip().upper()
            if not ticker:
                continue
            tickers.append(UniverseTicker(ticker=ticker, name_optional=(row.get("name_optional") or "").strip()))
            if max_tickers and len(tickers) >= max_tickers:
                break
    return tickers

