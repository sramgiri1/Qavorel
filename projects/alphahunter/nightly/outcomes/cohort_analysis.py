"""Cohort-level summaries for tracked candidate outcomes."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from ..config import resolve_path
from .outcome_types import CohortSummary


def build_cohort_summaries(outcome_records: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in outcome_records:
        outcome = record.get("outcome") or {}
        grouped[outcome.get("selection_date") or record.get("selection", {}).get("selection_date")].append(record)
    cohorts = [summarize_cohort(date, records, config) for date, records in sorted(grouped.items()) if date]
    return {
        "cohorts": [item.to_dict() for item in cohorts],
        "cohort_count": len(cohorts),
    }


def summarize_cohort(selection_date: str, records: list[dict[str, Any]], config: dict[str, Any]) -> CohortSummary:
    outcomes = [record.get("outcome") or {} for record in records]
    selections = [record.get("selection") or {} for record in records]
    current_returns = _values(outcome.get("current_return") for outcome in outcomes)
    max_gains = _values(outcome.get("max_gain_since_selection") for outcome in outcomes)
    drawdowns = _values(outcome.get("max_drawdown_since_selection") for outcome in outcomes)
    winner_threshold = config.get("analysis", {}).get("winner_threshold", 0.0)
    pending_counts: dict[str, int] = defaultdict(int)
    complete_counts: dict[str, int] = defaultdict(int)
    hit_rates = {}
    for name in ["one_day", "one_week", "one_month", "three_months"]:
        completed = []
        for outcome in outcomes:
            window = (outcome.get("outcome_windows") or {}).get(name, {})
            if window.get("status") == "pending":
                pending_counts[name] += 1
            if window.get("status") == "complete":
                complete_counts[name] += 1
                if isinstance(window.get("return_value"), (int, float)):
                    completed.append(float(window["return_value"]))
        hit_rates[name] = _hit_rate(completed, winner_threshold)
    return CohortSummary(
        selection_date=selection_date,
        candidate_count=len(records),
        average_brain_v2_score=_avg(_values(selection.get("brain_v2_score") for selection in selections)),
        average_confidence=_avg(_values(selection.get("confidence") for selection in selections)),
        average_current_return=_avg(current_returns),
        median_current_return=median(current_returns) if current_returns else None,
        one_day_hit_rate=hit_rates["one_day"],
        one_week_hit_rate=hit_rates["one_week"],
        one_month_hit_rate=hit_rates["one_month"],
        three_month_hit_rate=hit_rates["three_months"],
        average_max_gain=_avg(max_gains),
        average_max_drawdown=_avg(drawdowns),
        best_candidate=_best(outcomes),
        weakest_candidate=_weakest(outcomes),
        pending_window_counts=dict(pending_counts),
        completed_window_counts=dict(complete_counts),
    )


def write_cohort_outputs(cohort_summary: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output_dir = resolve_path(config["output"]["outcome_dir"])
    cohort_dir = output_dir / "cohorts"
    cohort_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for cohort in cohort_summary.get("cohorts", []):
        path = cohort_dir / f"{cohort['selection_date']}_cohort.json"
        path.write_text(json.dumps(cohort, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths[f"cohort_{cohort['selection_date']}"] = str(path)
    summary_path = output_dir / "cohort_summary.json"
    summary_path.write_text(json.dumps(cohort_summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["cohort_summary"] = str(summary_path)
    return paths


def _values(values: Any) -> list[float]:
    return [float(value) for value in values if isinstance(value, (int, float))]


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _hit_rate(values: list[float], threshold: float) -> float | None:
    return sum(1 for value in values if value > threshold) / len(values) if values else None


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
