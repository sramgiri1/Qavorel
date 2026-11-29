"""Types for earnings setup pipeline outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

SetupEngineStatus = Literal["full", "partial", "unavailable"]


@dataclass
class EarningsSetupResult:
    ticker: str
    setup_engine_status: SetupEngineStatus
    setup_engine_missing_fields: list[str] = field(default_factory=list)
    setup_engine_fallback_used: bool = False
    setup_engine_fallback_reason: str | None = None
    card: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
