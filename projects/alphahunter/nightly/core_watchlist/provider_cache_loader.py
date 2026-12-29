"""Load the provider-cache file that actually contains usable market data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path

DEFAULT_CACHE_DIR = "projects/alphahunter/output/nightly/provider_cache"


def load_provider_cache(ticker: str, cache_dir: str | Path | None = None) -> tuple[dict[str, Any], str]:
    directory = resolve_path(cache_dir or DEFAULT_CACHE_DIR)
    if not directory.exists():
        return {}, ""
    symbol = str(ticker or "").upper().replace(".", "-")
    candidates: list[tuple[int, float, Path, dict[str, Any]]] = []
    patterns = [f"canonical_{symbol}_*.json", f"*_{symbol}_*.json", f"*_{ticker}_*.json"]
    seen: set[Path] = set()
    for pattern in patterns:
        for path in directory.glob(pattern):
            if path in seen or not path.exists():
                continue
            seen.add(path)
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            data = payload.get("data", payload) if isinstance(payload, dict) else {}
            if not isinstance(data, dict):
                continue
            history = data.get("price_history") if isinstance(data.get("price_history"), list) else []
            score = 0
            if history:
                score += 100 + min(len(history), 2000)
            if data.get("market_cap") not in {None, ""}:
                score += 20
            if data.get("latest_price") not in {None, ""}:
                score += 10
            if path.name.startswith("canonical_"):
                score += 50
            candidates.append((score, path.stat().st_mtime, path, data))
    if not candidates:
        return {}, ""
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = candidates[0]
    if best[0] <= 0:
        return best[3], str(best[2])
    return best[3], str(best[2])


def write_canonical_provider_cache(ticker: str, data: dict[str, Any], cache_dir: str | Path | None = None) -> Path:
    directory = resolve_path(cache_dir or DEFAULT_CACHE_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    symbol = str(ticker or "").upper().replace(".", "-")
    path = directory / f"canonical_{symbol}_all.json"
    payload = {
        "provider": data.get("primary_provider") or "canonical",
        "ticker": symbol,
        "data_type": "all",
        "data": data,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
