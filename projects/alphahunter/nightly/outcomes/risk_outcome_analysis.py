"""Outcome summaries grouped by risk flag."""

from __future__ import annotations

from statistics import median
from typing import Any


def build_risk_outcome_summary(outcome_records: list[dict[str, Any]], winner_threshold: float = 0.0, minimum_sample_size: int = 5) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in outcome_records:
        selection = record.get("selection") or {}
        flags = selection.get("risk_flags") or ["none_flagged"]
        for flag in flags:
            grouped.setdefault(flag, []).append(record.get("outcome") or {})
    summaries = []
    for flag, outcomes in sorted(grouped.items()):
        returns = [float(item["current_return"]) for item in outcomes if isinstance(item.get("current_return"), (int, float))]
        drawdowns = [float(item["max_drawdown_since_selection"]) for item in outcomes if isinstance(item.get("max_drawdown_since_selection"), (int, float))]
        summaries.append({
            "risk_flag": flag,
            "count": len(outcomes),
            "average_current_return": _avg(returns),
            "median_current_return": median(returns) if returns else None,
            "hit_rate": sum(1 for value in returns if value > winner_threshold) / len(returns) if returns else None,
            "average_max_drawdown": _avg(drawdowns),
            "worst_outcome": min(returns) if returns else None,
            "low_sample_size": len(outcomes) < minimum_sample_size,
            "notes": "low_sample_size" if len(outcomes) < minimum_sample_size else "sample_size_sufficient",
        })
    return {"group_name": "risk_outcome_summary", "risk_flags": summaries}


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None
