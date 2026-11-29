"""Fundamental snapshot grading."""

from __future__ import annotations

from typing import Any

from .ticker_fundamental_grading import grade_ticker_fundamentals


def grade_fundamentals(fundamentals: dict[str, Any]) -> dict[str, Any]:
    return grade_ticker_fundamentals(fundamentals)


def _legacy_grade_fundamentals(fundamentals: dict[str, Any]) -> dict[str, Any]:
    if fundamentals.get("status") != "available":
        return {
            "grade": "N/A",
            "composite_fundamental_grade": "N/A",
            "growth_grade": "N/A",
            "profitability_grade": "N/A",
            "valuation_grade": "N/A",
            "balance_sheet_grade": "N/A",
            "cash_flow_grade": "N/A",
            "status": "unavailable",
            "reason": fundamentals.get("unavailable_reason") or "fundamental fields unavailable",
        }
    revenue_growth = _num(fundamentals.get("revenue_growth"))
    eps_growth = _num(fundamentals.get("eps_growth"))
    gross_margin = _num(fundamentals.get("gross_margin"))
    debt = _num(fundamentals.get("debt_to_equity"))
    pe = _num(fundamentals.get("forward_pe") or fundamentals.get("trailing_pe"))
    growth_score = 0
    if revenue_growth is not None:
        growth_score += 2 if revenue_growth > 0.15 else 1 if revenue_growth > 0 else -1
    if eps_growth is not None:
        growth_score += 2 if eps_growth > 0.15 else 1 if eps_growth > 0 else -1
    profitability_score = 0
    if gross_margin is not None:
        profitability_score += 2 if gross_margin > 0.55 else 1 if gross_margin > 0.35 else -1
    balance_score = 0
    if debt is not None:
        balance_score += 2 if debt < 80 else -1 if debt > 200 else 0
    valuation_score = 0
    if pe is not None:
        valuation_score += 2 if pe < 35 else -1 if pe > 80 else 0
    cash_flow_score = 0
    fcf = _num(fundamentals.get("free_cash_flow"))
    if fcf is not None:
        cash_flow_score += 2 if fcf > 0 else -1
    composite = growth_score + profitability_score + balance_score + valuation_score
    return {
        "grade": _grade(composite),
        "composite_fundamental_grade": _grade(composite),
        "growth_grade": _component_grade(growth_score),
        "profitability_grade": _component_grade(profitability_score),
        "valuation_grade": _component_grade(valuation_score),
        "balance_sheet_grade": _component_grade(balance_score),
        "cash_flow_grade": _component_grade(cash_flow_score),
        "status": "available",
        "score": composite,
        "growth_score": growth_score,
        "profitability_score": profitability_score,
        "valuation_score": valuation_score,
        "balance_sheet_score": balance_score,
        "cash_flow_score": cash_flow_score,
        "summary": "Composite grade is split into growth, profitability, valuation, and balance-sheet components.",
    }


def _grade(score: float) -> str:
    if score >= 5:
        return "A"
    if score >= 3:
        return "B"
    if score >= 1:
        return "C"
    if score >= -1:
        return "D"
    return "F"


def _component_grade(score: float) -> str:
    if score >= 2:
        return "A"
    if score >= 1:
        return "B"
    if score == 0:
        return "C"
    if score >= -1:
        return "D"
    return "F"


def _num(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
