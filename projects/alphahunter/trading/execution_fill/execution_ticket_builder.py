"""Ticket builder adapters for execution fill."""

from __future__ import annotations

from typing import Any


def ticket_to_dict(ticket: Any) -> dict[str, Any]:
    if hasattr(ticket, "to_dict"):
        return ticket.to_dict()
    if isinstance(ticket, dict):
        return ticket
    return {"value": str(ticket)}
