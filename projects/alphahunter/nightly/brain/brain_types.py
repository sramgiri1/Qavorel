"""Small typed structures for Brain v2 outputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class BrainScore:
    ticker: str
    brain_v2_score: float
    brain_v2_rank: int | None
    ranking_bucket: str
    components: dict[str, float]
    why_now: str
    positive_drivers: list[str] = field(default_factory=list)
    negative_drivers: list[str] = field(default_factory=list)
    flags: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    score_change: float | None = None
    brain_score_change: float | None = None
    previous_rank: int | None = None
    current_rank: int | None = None
    new_entrant: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BrainRunSummary:
    generated_at: str
    brain_name: str
    candidates_scored: int
    top_25_count: int
    new_entrant_count: int
    score_gainer_count: int
    breakout_candidate_count: int
    volume_surge_count: int
    upcoming_earnings_count: int
    high_risk_count: int
    low_confidence_count: int
    sector_summary: dict[str, Any]
    tailwind_summary: dict[str, int]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

