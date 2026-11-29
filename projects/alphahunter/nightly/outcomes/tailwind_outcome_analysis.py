"""Outcome summaries grouped by deterministic tailwind category."""

from __future__ import annotations

from statistics import median
from typing import Any


def build_tailwind_outcome_summary(outcome_records: list[dict[str, Any]], winner_threshold: float = 0.0, minimum_sample_size: int = 5) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in outcome_records:
        category = (record.get("selection") or {}).get("tailwind_category") or "none_or_unknown"
        grouped.setdefault(category, []).append(record.get("outcome") or {})
    summaries = []
    for category, outcomes in sorted(grouped.items()):
        returns = [float(item["current_return"]) for item in outcomes if isinstance(item.get("current_return"), (int, float))]
        gains = [float(item["max_gain_since_selection"]) for item in outcomes if isinstance(item.get("max_gain_since_selection"), (int, float))]
        drawdowns = [float(item["max_drawdown_since_selection"]) for item in outcomes if isinstance(item.get("max_drawdown_since_selection"), (int, float))]
        summaries.append({
            "tailwind_category": category,
            "count": len(outcomes),
            "average_current_return": _avg(returns),
            "median_current_return": median(returns) if returns else None,
            "hit_rate": sum(1 for value in returns if value > winner_threshold) / len(returns) if returns else None,
            "average_max_gain": _avg(gains),
            "average_max_drawdown": _avg(drawdowns),
            "top_candidate": _best(outcomes),
            "weakest_candidate": _weakest(outcomes),
            "low_sample_size": len(outcomes) < minimum_sample_size,
        })
    return {"group_name": "tailwind_outcome_summary", "tailwinds": summaries}


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _best(outcomes: list[dict[str, Any]]) -> dict[str, Any] | None:
    valid = [item for item in outcomes if isinstance(item.get("current_return"), (int, float))]
    if not valid:
        return None
    item = max(valid, key=lambda outcome: outcome["current_return"])
    return {"ticker": item.get("ticker"), "return": item.get("current_return")}


def _weakest(outcomes: list[dict[str, Any]]) -> dict[str, Any] | None:
    valid = [item for item in outcomes if isinstance(item.get("current_return"), (int, float))]
    if not valid:
        return None
    item = min(valid, key=lambda outcome: outcome["current_return"])
    return {"ticker": item.get("ticker"), "return": item.get("current_return")}
