"""Quote timestamp parsing and freshness checks for order pricing."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any


DEFAULT_MAX_QUOTE_AGE_SECONDS = 30.0


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_quote_timestamp(value: Any) -> datetime | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        raw = float(value)
        if raw > 10_000_000_000:
            raw = raw / 1000.0
        try:
            return datetime.fromtimestamp(raw, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(str(value))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        return None


def quote_age_seconds(
    *,
    quote_timestamp: Any = None,
    fetched_at: Any = None,
    now: datetime | None = None,
) -> float | None:
    current = now or utc_now()
    stamp = parse_quote_timestamp(quote_timestamp) or parse_quote_timestamp(fetched_at)
    if stamp is None:
        return None
    return max(0.0, (current - stamp.astimezone(timezone.utc)).total_seconds())


def classify_quote_freshness(
    *,
    quote_timestamp: Any = None,
    fetched_at: Any = None,
    realtime_status: str | None = None,
    provider: str | None = None,
    max_age_seconds: float = DEFAULT_MAX_QUOTE_AGE_SECONDS,
    now: datetime | None = None,
) -> dict[str, Any]:
    age = quote_age_seconds(quote_timestamp=quote_timestamp, fetched_at=fetched_at, now=now)
    provider_name = str(provider or "").lower()
    status = str(realtime_status or "unknown").lower()
    delayed = status in {"delayed", "unknown", "sandbox_sample"} or provider_name == "yfinance"
    if age is None:
        freshness = "unknown"
    elif age > float(max_age_seconds):
        freshness = "stale"
    else:
        freshness = "fresh"
    return {
        "quote_age_seconds": None if age is None else round(age, 3),
        "quote_freshness_status": freshness,
        "quote_is_delayed": delayed,
        "quote_is_stale": freshness != "fresh",
        "max_quote_age_seconds": float(max_age_seconds),
    }


def order_quote_blockers(row: dict[str, Any], *, require_realtime: bool = True, max_age_seconds: float = DEFAULT_MAX_QUOTE_AGE_SECONDS) -> list[str]:
    blockers: list[str] = []
    provider = str(row.get("quote_provider") or row.get("final_quote_provider") or "").lower()
    realtime_status = str(row.get("quote_realtime_status") or row.get("final_quote_status") or "").lower()
    freshness = classify_quote_freshness(
        quote_timestamp=row.get("quote_timestamp") or row.get("final_quote_timestamp"),
        fetched_at=row.get("quote_fetched_at") or row.get("final_quote_fetched_at"),
        realtime_status=realtime_status,
        provider=provider,
        max_age_seconds=max_age_seconds,
    )
    if provider == "yfinance" or realtime_status == "delayed":
        blockers.append("delayed_quote_not_allowed_for_order_pricing")
    if freshness["quote_age_seconds"] is None:
        blockers.append("quote_timestamp_missing")
    elif freshness["quote_is_stale"]:
        blockers.append("stale_quote")
    if require_realtime and realtime_status != "realtime":
        blockers.append(f"quote_not_realtime_{realtime_status or 'unknown'}")
    return blockers
