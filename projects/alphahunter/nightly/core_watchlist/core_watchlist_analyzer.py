"""Helpers for using Core 50 as the scanner universe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .core_watchlist_integration import core_universe_path, run_core_watchlist


def apply_core_watchlist_universe(config: dict[str, Any], config_path: str | None = None, *, rebuild: bool = False, target_count: int | None = None) -> tuple[dict[str, Any], str | None]:
    path = Path(core_universe_path(config_path))
    if rebuild or not path.exists():
        run_core_watchlist(config_path, target_count=target_count)
    if path.exists():
        updated = dict(config)
        updated["universe_file"] = str(path)
        updated["_core_watchlist_enabled"] = True
        updated["max_market_cap"] = max(float(updated.get("max_market_cap", 0) or 0), 10_000_000_000_000)
        updated["min_market_cap"] = max(float(updated.get("min_market_cap", 0) or 0), 10_000_000_000)
        updated["min_avg_dollar_volume_30d"] = max(float(updated.get("min_avg_dollar_volume_30d", 0) or 0), 50_000_000)
        if target_count:
            updated["max_tickers_per_run"] = max(int(updated.get("max_tickers_per_run", 0) or 0), int(target_count))
        return updated, str(path)
    return config, None
