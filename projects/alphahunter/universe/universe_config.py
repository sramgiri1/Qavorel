"""Config, seed, and market-cap bucket loading for the universe builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from universe_types import MarketCapBucket, UniverseConfig

UNIVERSE_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = UNIVERSE_DIR.parent
DEFAULT_CONFIG_PATH = UNIVERSE_DIR / "config" / "universe_config.example.json"
DEFAULT_BUCKETS_PATH = UNIVERSE_DIR / "config" / "market_cap_buckets.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return ALPHAHUNTER_DIR.parents[1] / path


def load_json(path: str | Path) -> Any:
    resolved = resolve_path(path)
    with resolved.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_universe_config(path: str | Path = DEFAULT_CONFIG_PATH) -> UniverseConfig:
    data = load_json(path)
    return UniverseConfig(
        universe_name=data["universe_name"],
        schema_version=data["schema_version"],
        input_mode=data["input_mode"],
        provider_name=data["provider_name"],
        seed_file=data["seed_file"],
        filters=data["filters"],
        output=data["output"],
    )


def load_seed_symbols(seed_file: str | Path) -> list[str]:
    data = load_json(seed_file)
    symbols = data.get("symbols", [])
    if not isinstance(symbols, list):
        raise ValueError("Seed file symbols must be a list.")
    return [str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()]


def load_market_cap_buckets(path: str | Path = DEFAULT_BUCKETS_PATH) -> list[MarketCapBucket]:
    data = load_json(path)
    return [
        MarketCapBucket(
            name=bucket["name"],
            min_market_cap=bucket["min_market_cap"],
            max_market_cap=bucket["max_market_cap"],
        )
        for bucket in data["buckets"]
    ]


def assign_market_cap_bucket(market_cap: float | None, buckets: list[MarketCapBucket]) -> str:
    if market_cap is None:
        return "unknown"
    for bucket in buckets:
        if bucket.name == "unknown":
            continue
        min_value = bucket.min_market_cap
        max_value = bucket.max_market_cap
        if min_value is None and max_value is not None and market_cap < max_value:
            return bucket.name
        if max_value is None and min_value is not None and market_cap > min_value:
            return bucket.name
        if min_value is not None and max_value is not None and min_value <= market_cap < max_value:
            return bucket.name
    return "unknown"
