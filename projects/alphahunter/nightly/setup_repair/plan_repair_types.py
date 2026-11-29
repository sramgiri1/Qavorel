"""Types for quote-refresh plan repair."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlanRepairResult:
    ticker: str
    status: str
    plan_source: str
    price_drift_pct: float | None = None
    reason: str | None = None
    repaired_fields: dict[str, Any] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.status == "repaired"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "status": self.status,
            "plan_source": self.plan_source,
            "price_drift_pct": self.price_drift_pct,
            "reason": self.reason,
            "repaired_fields": self.repaired_fields,
            "missing_fields": self.missing_fields,
            "warnings": self.warnings,
            "errors": self.errors,
        }
