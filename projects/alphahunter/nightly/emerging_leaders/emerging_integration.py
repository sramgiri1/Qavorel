"""Integration entry points for Emerging Leaders."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .emerging_config import load_emerging_config
from .emerging_renderer import write_emerging_outputs
from .emerging_selector import select_emerging_leaders


def run_emerging_leaders(
    config_path: str | Path | None = None,
    *,
    top_n: int | None = None,
    universe: str | None = None,
    watchlist: str | list[str] | None = None,
    watchlist_file: str | Path | None = None,
) -> dict[str, Any]:
    config = load_emerging_config(config_path)
    if watchlist:
        config["watchlist"] = watchlist
    if watchlist_file:
        config["watchlist_file"] = str(watchlist_file)
    payload = select_emerging_leaders(config, top_n=top_n, universe=universe)
    output_paths = write_emerging_outputs(payload, config)
    payload["output_paths"] = output_paths
    return payload
