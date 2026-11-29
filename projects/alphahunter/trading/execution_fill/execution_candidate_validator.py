"""Validation adapters for execution fill."""

from __future__ import annotations

from typing import Any, Callable


QuoteValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
NewsValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
TicketBuilder = Callable[[dict[str, Any], str, str, int, str], Any]
