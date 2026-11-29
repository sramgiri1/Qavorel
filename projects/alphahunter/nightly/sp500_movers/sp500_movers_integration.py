"""Integration entry points for S&P 500 movers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .sp500_movers_config import load_sp500_movers_config
from .sp500_movers_engine import build_sp500_movers
from .sp500_movers_renderer import write_sp500_movers_outputs


def run_sp500_movers(config_path: str | Path | dict[str, Any] | None = None, *, count: int = 5) -> dict[str, Any]:
    if isinstance(config_path, dict):
        config = load_sp500_movers_config(None)
        config.update(config_path)
    else:
        config = load_sp500_movers_config(config_path)
    top_movers = config.get("top_movers", {}) if isinstance(config.get("top_movers"), dict) else {}
    mover_config = {
        "core_watchlist_json": config.get("input_files", {}).get("core_watchlist_json", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json")
        if isinstance(config.get("input_files"), dict)
        else "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json",
        "include_live_gainers": bool(config.get("include_live_gainers", False)),
        "live_sp500_gainers_json": config.get("live_sp500_gainers_json", "projects/alphahunter/output/nightly/live_gainers/latest_sp500_gainers.json"),
    }
    payload = build_sp500_movers(mover_config, count=count or int(top_movers.get("count", 5) or 5))
    output_paths = write_sp500_movers_outputs(payload)
    payload["output_paths"] = output_paths
    return payload
