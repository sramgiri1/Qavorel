"""Ranking helpers for Brain v2."""

from __future__ import annotations

from typing import Any


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def percentile_from_rank(rank: int, count: int) -> float:
    if count <= 1:
        return 1.0
    return 1.0 - ((rank - 1) / (count - 1))


def ranking_bucket(score: float) -> str:
    if score >= 80:
        return "leader"
    if score >= 65:
        return "strong_candidate"
    if score >= 50:
        return "watchlist_candidate"
    return "lower_priority"


def assign_brain_ranks(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked = sorted(
        candidates,
        key=lambda item: (
            item.get("brain_v2", {}).get("brain_v2_score", 0),
            item.get("confidence", 0),
            item.get("score", 0),
        ),
        reverse=True,
    )
    for rank, candidate in enumerate(ranked, start=1):
        candidate.setdefault("brain_v2", {})["brain_v2_rank"] = rank
        candidate["brain_v2"]["current_rank"] = rank
    return ranked

