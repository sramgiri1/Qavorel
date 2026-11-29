"""Analyze technical performance by directional/technical alignment."""

from __future__ import annotations

from typing import Any

from .technical_cohorts import evaluate_cohorts


def analyze_alignment_performance(events: list[dict[str, Any]], windows: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    rows = evaluate_cohorts(events, windows, config, include=lambda cohort_type: cohort_type in {"alignment_category", "directional_technical"})
    return [
        {
            "category": row["cohort_name"],
            "cohort_type": row["cohort_type"],
            "window_name": row["window_name"],
            "metrics": row,
        }
        for row in rows
    ]


def alignment_questions_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "buy_with_strong_technical_rows": _matching(rows, "BUY + Strong Technical Confirmation"),
        "buy_with_overextended_rows": _matching(rows, "buy_with_overextended_risk"),
        "sell_review_positive_technical_rows": _matching(rows, "sell_review_with_positive_technicals"),
        "watch_strong_technical_rows": _matching(rows, "watch_with_strong_technicals"),
        "needs_review_strong_technical_rows": _matching(rows, "needs_review_with_strong_technicals"),
    }


def _matching(rows: list[dict[str, Any]], needle: str) -> int:
    return sum(1 for row in rows if needle in str(row.get("category") or row.get("cohort_name") or ""))
