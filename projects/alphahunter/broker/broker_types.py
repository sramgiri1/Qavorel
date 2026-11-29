"""Shared broker dataclasses."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class BrokerAuditEvent:
    event_type: str
    timestamp: str
    broker: str = "etrade"
    environment: str = "sandbox"
    status: str = "info"
    message: str = ""
    safe_details: dict[str, Any] = field(default_factory=dict)
    correlation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BrokerHealthStatus:
    broker_name: str = "etrade"
    enabled: bool = False
    environment: str = "sandbox"
    mode: str = "disabled"
    read_only_connected: bool = False
    production_preview_enabled: bool = False
    sandbox_place_enabled: bool = False
    live_place_enabled: bool = False
    kill_switch_enabled: bool = True
    order_activity: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

