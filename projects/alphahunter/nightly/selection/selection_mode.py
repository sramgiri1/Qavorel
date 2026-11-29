"""Selection mode resolution for nightly candidate fill."""

from __future__ import annotations

from typing import Any


DEFAULT_SELECTION_MODE = "cache-first"
VALID_SELECTION_MODES = {"live-first", "cache-first", "latest-only"}


def normalize_selection_mode(value: Any, *, provider_mode: str | None = None) -> str:
    text = str(value or "").strip().lower()
    if text in VALID_SELECTION_MODES:
        return text
    return selection_mode_for_provider_mode(provider_mode)


def selection_mode_for_provider_mode(provider_mode: str | None) -> str:
    mode = str(provider_mode or "").strip().lower()
    if mode in {"live", "yfinance-only", "fmp-live"}:
        return "live-first"
    if mode in {"local-outputs-only"}:
        return "latest-only"
    if mode in {"cache-only", "cache-first"}:
        return "cache-first"
    return DEFAULT_SELECTION_MODE
