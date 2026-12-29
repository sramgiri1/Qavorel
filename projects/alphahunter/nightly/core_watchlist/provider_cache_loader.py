"""Load the provider-cache file that actually contains usable market data."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ..config import resolve_path
from ..daily_bar_freshness import sanitize_price_history

DEFAULT_CACHE_DIR = "projects/alphahunter/output/nightly/provider_cache"
DEFAULT_TTL_SECONDS = 12 * 3600
_CACHE_INDEX: dict[str, dict[str, list[Path]]] = {}
_CACHE_MEMO: dict[tuple[str, str, bool], tuple[dict[str, Any], str]] = {}


def clear_provider_cache_memo() -> None:
    _CACHE_INDEX.clear()
    _CACHE_MEMO.clear()


def _ticker_from_cache_name(name: str) -> str:
    stem = name[:-5] if name.endswith(".json") else name
    if stem.startswith("canonical_") and stem.endswith("_all"):
        return stem[len("canonical_") : -len("_all")].upper()
    parts = stem.split("_")
    if len(parts) >= 2:
        return parts[1].upper()
    if stem and stem.replace("-", "").replace(".", "").isalnum():
        return stem.upper()
    return ""


def _index_cache_dir(directory: Path) -> dict[str, list[Path]]:
    key = str(directory)
    cached = _CACHE_INDEX.get(key)
    if cached is not None:
        return cached
    index: dict[str, list[Path]] = {}
    if directory.exists():
        for path in directory.glob("*.json"):
            ticker = _ticker_from_cache_name(path.name)
            if ticker:
                index.setdefault(ticker, []).append(path)
    _CACHE_INDEX[key] = index
    return index


def trading_session_date() -> str:
    try:
        from ..replay_clock import utc_now as clock_now

        return clock_now().astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def utc_now() -> str:
    from ..replay_clock import utc_now as clock_now

    return clock_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def cache_payload_is_fresh(payload: dict[str, Any], *, ttl_seconds: int = DEFAULT_TTL_SECONDS, session_date: str | None = None) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("stale") is True:
        return False
    data = payload.get("data", payload) if isinstance(payload.get("data", payload), dict) else {}
    if data.get("stale") is True:
        return False
    from ..daily_bar_freshness import cache_needs_post_close_refresh

    if cache_needs_post_close_refresh(payload):
        return False
    session = session_date or trading_session_date()
    recorded_session = str(payload.get("session_date") or data.get("session_date") or "")
    stamp = str(payload.get("cached_at") or data.get("cached_at") or "")
    if not stamp and not recorded_session:
        return False
    if recorded_session and recorded_session != session:
        return False
    if stamp:
        try:
            cached_at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if cached_at.tzinfo is None:
                cached_at = cached_at.replace(tzinfo=timezone.utc)
            from ..replay_clock import utc_now as clock_now

            if clock_now() - cached_at > timedelta(seconds=ttl_seconds):
                return False
        except Exception:
            return False
    return True


def load_provider_cache(
    ticker: str,
    cache_dir: str | Path | None = None,
    *,
    prefer_fresh: bool = True,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> tuple[dict[str, Any], str]:
    directory = resolve_path(cache_dir or DEFAULT_CACHE_DIR)
    if not directory.exists():
        return {}, ""
    symbol = str(ticker or "").upper().replace(".", "-")
    memo_key = (str(directory), symbol, bool(prefer_fresh))
    if memo_key in _CACHE_MEMO:
        data, path = _CACHE_MEMO[memo_key]
        return dict(data), path
    candidates: list[tuple[int, float, Path, dict[str, Any], dict[str, Any]]] = []
    index = _index_cache_dir(directory)
    paths = list(index.get(symbol, [])) + list(index.get(str(ticker or "").upper(), []))
    seen: set[Path] = set()
    session = trading_session_date()
    for path in paths:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        data = payload.get("data", payload) if isinstance(payload.get("data", payload), dict) else {}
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
        fresh = cache_payload_is_fresh(payload, ttl_seconds=ttl_seconds, session_date=session)
        if prefer_fresh and fresh:
            score += 500
        elif payload.get("stale") or data.get("stale"):
            score -= 200
        candidates.append((score, path.stat().st_mtime, path, data, payload))
    if not candidates:
        return {}, ""
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = candidates[0]
    data = dict(best[3])
    payload = best[4]
    data.setdefault("cached_at", payload.get("cached_at"))
    data.setdefault("session_date", payload.get("session_date"))
    has_freshness_metadata = bool(payload.get("cached_at") or payload.get("session_date") or data.get("cached_at") or data.get("session_date"))
    expired = has_freshness_metadata and not cache_payload_is_fresh(payload, ttl_seconds=ttl_seconds, session_date=session)
    data["stale"] = bool(payload.get("stale") or data.get("stale") or expired)
    if payload.get("stale_reason"):
        data["stale_reason"] = payload.get("stale_reason")
    history = data.get("price_history") if isinstance(data.get("price_history"), list) else []
    data["price_history"] = sanitize_price_history(history)
    if data["price_history"]:
        last = data["price_history"][-1]
        data["latest_price"] = data.get("latest_price") or last.get("adjusted_close") or last.get("close")
    _CACHE_MEMO[memo_key] = (dict(data), str(best[2]))
    return data, str(best[2])


def write_canonical_provider_cache(
    ticker: str,
    data: dict[str, Any],
    cache_dir: str | Path | None = None,
    *,
    stale: bool = False,
    stale_reason: str | None = None,
) -> Path:
    directory = resolve_path(cache_dir or DEFAULT_CACHE_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    symbol = str(ticker or "").upper().replace(".", "-")
    path = directory / f"canonical_{symbol}_all.json"
    payload_data = dict(data)
    history = payload_data.get("price_history") if isinstance(payload_data.get("price_history"), list) else []
    payload_data["price_history"] = sanitize_price_history(history)
    payload_data["stale"] = bool(stale)
    clear_provider_cache_memo()
    payload = {
        "cached_at": utc_now(),
        "session_date": trading_session_date(),
        "provider": payload_data.get("primary_provider") or "canonical",
        "ticker": symbol,
        "data_type": "all",
        "stale": bool(stale),
        "data": payload_data,
    }
    if stale_reason:
        payload["stale_reason"] = stale_reason
        payload_data["stale_reason"] = stale_reason
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    clear_provider_cache_memo()
    return path


def mark_canonical_cache_stale(ticker: str, cache_dir: str | Path | None = None, *, reason: str = "refresh_failed") -> Path | None:
    directory = resolve_path(cache_dir or DEFAULT_CACHE_DIR)
    symbol = str(ticker or "").upper().replace(".", "-")
    path = directory / f"canonical_{symbol}_all.json"
    if not path.exists():
        data, existing = load_provider_cache(ticker, cache_dir, prefer_fresh=False)
        if not existing:
            return None
        path = Path(existing)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    payload["stale"] = True
    payload["stale_reason"] = reason
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    data["stale"] = True
    data["stale_reason"] = reason
    payload["data"] = data
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    clear_provider_cache_memo()
    return path


def _float(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
