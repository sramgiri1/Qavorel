"""Track candidates that dropped from the Top 25."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


def detect_dropped_candidates(memory: list[dict[str, Any]], current_candidates: list[dict[str, Any]], outcomes_by_ticker: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    current = {candidate["ticker"]: candidate for candidate in current_candidates}
    dropped = []
    for record in memory:
        ticker = record.get("ticker")
        if not ticker or ticker in current:
            continue
        outcome = outcomes_by_ticker.get(ticker, {})
        dropped.append({
            "ticker": ticker,
            "company_name": record.get("company_name") or ticker,
            "last_seen_date": record.get("last_seen_date"),
            "last_rank": record.get("latest_rank"),
            "last_brain_v2_score": record.get("latest_brain_v2_score"),
            "current_rank": None,
            "current_brain_v2_score": None,
            "score_change": None,
            "reason_inferred": _reason(record, outcome),
            "risk_flags": record.get("latest_risk_flags", []),
            "outcome_context": outcome,
            "status": "dropped",
        })
    return dropped


def write_dropped(path_value: str | Path, dropped: list[dict[str, Any]]) -> None:
    path = resolve_path(path_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dropped, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _reason(record: dict[str, Any], outcome: dict[str, Any]) -> str:
    if isinstance(outcome.get("current_return"), (int, float)) and outcome["current_return"] < -0.05:
        return "outcome_weakened"
    if record.get("latest_status") == "data_issue":
        return "data_quality_declined"
    if record.get("latest_status") == "high_risk":
        return "risk_flags_increased"
    return "no_longer_in_universe" if record.get("latest_status") == "dropped" else "unknown"
