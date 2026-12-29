"""Optional pinned clock for point-in-time replay."""

from __future__ import annotations

from datetime import datetime, timezone

_PINNED_UTC: datetime | None = None


def pin_clock(when: datetime | None) -> None:
    global _PINNED_UTC
    if when is None:
        _PINNED_UTC = None
        return
    current = when
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    _PINNED_UTC = current.astimezone(timezone.utc)


def utc_now() -> datetime:
    return _PINNED_UTC or datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def pinned() -> bool:
    return _PINNED_UTC is not None
