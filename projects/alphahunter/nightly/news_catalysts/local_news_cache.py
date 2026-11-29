"""Local cache for news catalyst provider responses."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

from projects.alphahunter.automation.automation_config import resolve_path

from .news_types import NewsCatalystEvent, utc_now


CACHE_DIR = resolve_path("projects/alphahunter/output/cache/news_catalysts")


def cache_path(ticker: str, provider: str, lookback_hours: int) -> Path:
    safe_ticker = re.sub(r"[^A-Z0-9._-]", "_", ticker.upper())
    safe_provider = re.sub(r"[^a-z0-9._-]", "_", provider.lower())
    if safe_provider in {"finnhub", "marketaux"}:
        from_date, to_date = _date_range(lookback_hours, utc=safe_provider == "marketaux")
        return CACHE_DIR / safe_provider / f"{safe_ticker}_{from_date}_{to_date}.json"
    date_key = datetime.now(timezone.utc).strftime("%Y%m%d")
    return CACHE_DIR / f"{safe_ticker}_{safe_provider}_{lookback_hours}h_{date_key}.json"


def load_cached_events(
    ticker: str,
    provider: str,
    lookback_hours: int,
    *,
    freshness_max_hours: int,
    stale_max_hours: int | None = None,
) -> tuple[list[NewsCatalystEvent], str, Path | None]:
    path = _latest_cache_path(ticker, provider, lookback_hours)
    if path is None or not path.exists():
        return [], "missing", None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], "unusable", path
    generated_at = str(payload.get("fetched_at") or payload.get("generated_at") or "")
    try:
        stamp = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        age_hours = (datetime.now(timezone.utc) - stamp).total_seconds() / 3600
    except Exception:
        age_hours = freshness_max_hours + 1
    stale_max = stale_max_hours if stale_max_hours is not None else max(freshness_max_hours, 168)
    rows = payload.get("events", []) if isinstance(payload.get("events"), list) else []
    events = [NewsCatalystEvent(**row) for row in rows if isinstance(row, dict)]
    if age_hours <= freshness_max_hours:
        status = "fresh" if events else "fresh_empty"
    elif age_hours <= stale_max:
        status = "stale"
    else:
        status = "expired"
    return events, status, path


def _latest_cache_path(ticker: str, provider: str, lookback_hours: int) -> Path | None:
    today_path = cache_path(ticker, provider, lookback_hours)
    if today_path.exists():
        return today_path
    safe_ticker = re.sub(r"[^A-Z0-9._-]", "_", ticker.upper())
    safe_provider = re.sub(r"[^a-z0-9._-]", "_", provider.lower())
    if safe_provider in {"finnhub", "marketaux"}:
        matches = sorted((CACHE_DIR / safe_provider).glob(f"{safe_ticker}_*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        return matches[0] if matches else None
    matches = sorted(CACHE_DIR.glob(f"{safe_ticker}_{safe_provider}_{lookback_hours}h_*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
    return matches[0] if matches else None


def write_cached_events(ticker: str, provider: str, lookback_hours: int, events: list[NewsCatalystEvent]) -> Path:
    path = cache_path(ticker, provider, lookback_hours)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = utc_now()
    provider_key = provider.replace("-", "_").lower()
    window: dict[str, Any] = {}
    if provider_key == "marketaux":
        from_utc, to_utc = _date_range(lookback_hours, utc=True)
        window.update({"from_utc": from_utc, "to_utc": to_utc})
    cache_fresh_until = (datetime.now(timezone.utc) + timedelta(hours=24)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cache_stale_until = (datetime.now(timezone.utc) + timedelta(hours=168)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    path.write_text(
        json.dumps(
            {
                "generated_at": now,
                "fetched_at": now,
                "ticker": ticker.upper(),
                "provider": provider,
                "provider_status": "succeeded" if events else "no_results",
                "lookback_hours": lookback_hours,
                "article_count": len(events),
                "normalized_event_count": len(events),
                "api_call_used": True,
                "cache_fresh_until": cache_fresh_until,
                "cache_stale_until": cache_stale_until,
                **window,
                "events": [event.to_dict() for event in events],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _date_range(lookback_hours: int, *, utc: bool = False) -> tuple[str, str]:
    tz = timezone.utc if utc else (ZoneInfo("America/New_York") if ZoneInfo is not None else timezone.utc)
    now = datetime.now(tz)
    start = now - timedelta(hours=lookback_hours)
    if utc:
        return _compact_utc(start), _compact_utc(now)
    return start.date().isoformat(), now.date().isoformat()


def _compact_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z").replace(":", "").replace("-", "")
