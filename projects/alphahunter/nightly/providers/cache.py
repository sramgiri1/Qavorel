"""Lightweight JSON cache for provider responses."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path


class ProviderCache:
    def __init__(self, cache_config: dict[str, Any]) -> None:
        self.enabled = bool(cache_config.get("enabled", True))
        self.cache_dir = resolve_path(cache_config.get("cache_dir", "projects/alphahunter/output/nightly/provider_cache"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0

    def path_for(self, provider: str, ticker: str, data_type: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{provider}_{ticker}_{data_type}").strip("_")
        return self.cache_dir / f"{safe}.json"

    def get(self, provider: str, ticker: str, data_type: str, ttl_seconds: int) -> dict[str, Any] | None:
        if not self.enabled:
            self.misses += 1
            return None
        path = self.path_for(provider, ticker, data_type)
        if not path.exists():
            self.misses += 1
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            cached_at = datetime.fromisoformat(payload["cached_at"].replace("Z", "+00:00"))
            if datetime.now(timezone.utc) - cached_at > timedelta(seconds=ttl_seconds):
                self.misses += 1
                return None
            self.hits += 1
            return payload.get("data")
        except Exception:
            self.misses += 1
            return None

    def set(self, provider: str, ticker: str, data_type: str, data: dict[str, Any]) -> Path:
        path = self.path_for(provider, ticker, data_type)
        if not self.enabled:
            return path
        payload = {
            "cached_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "provider": provider,
            "ticker": ticker,
            "data_type": data_type,
            "data": data,
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return path

