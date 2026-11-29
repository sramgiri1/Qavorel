"""GAAP/adjusted-aware fundamental grading."""

from __future__ import annotations

from typing import Any


def grade_ticker_fundamentals(fundamentals: dict[str, Any]) -> dict[str, Any]:
    if fundamentals.get("status") != "available":
        return {
            "grade": "N/A",
            "composite_fundamental_grade": "N/A",
            "growth_grade": "N/A",
            "gross_margin_grade": "N/A",
            "gaap_profitability_grade": "N/A",
            "adjusted_profitability_grade": "N/A",
            "operating_profitability_grade": "N/A",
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
    operating_margin = _num(fundamentals.get("operating_margin"))
    net_margin = _num(fundamentals.get("net_margin"))
    roe = _num(fundamentals.get("return_on_equity"))
    roa = _num(fundamentals.get("return_on_assets"))
    adjusted_ebitda = _num(fundamentals.get("adjusted_ebitda"))
    debt = _num(fundamentals.get("debt_to_equity"))
    fcf = _num(fundamentals.get("free_cash_flow"))
    pe = _num(fundamentals.get("forward_pe") or fundamentals.get("trailing_pe"))
    ps = _num(fundamentals.get("price_to_sales"))

    growth_score = _score_growth(revenue_growth, eps_growth)
    gross_score = 2 if gross_margin is not None and gross_margin >= 0.55 else 1 if gross_margin is not None and gross_margin >= 0.35 else 0 if gross_margin is None else -1
    gaap_score = _score_gaap_profitability(net_margin, operating_margin, roe, roa)
    adjusted_score = 1 if adjusted_ebitda is not None and adjusted_ebitda > 0 else 0 if adjusted_ebitda is None else -1
    operating_score = 2 if operating_margin is not None and operating_margin > 0.12 else 1 if operating_margin is not None and operating_margin > 0 else -1 if operating_margin is not None else 0
    balance_score = 2 if debt is not None and debt < 80 else -1 if debt is not None and debt > 200 else 0
    cash_score = 2 if fcf is not None and fcf > 0 else -1 if fcf is not None else 0
    valuation_score = 1
    if pe is not None:
        valuation_score += 1 if pe < 35 else -1 if pe > 80 else 0
    if ps is not None:
        valuation_score += 1 if ps < 6 else -1 if ps > 12 else 0

    warnings: list[str] = []
    if gaap_score < 0 and adjusted_score > 0:
        warnings.append("GAAP loss, adjusted profitability positive.")
    if gaap_score < 0:
        warnings.append("Negative GAAP profitability prevents Profitability Grade A.")

    weighted = (
        growth_score * 1.25
        + gross_score * 0.75
        + gaap_score * 1.35
        + adjusted_score * 0.55
        + valuation_score * 0.9
        + balance_score * 0.7
        + cash_score * 0.7
    )
    composite = _grade(weighted)
    if gaap_score < 0 and composite == "A":
        composite = "B"
    if valuation_score < 0 and gaap_score < 1 and composite in {"A", "B"}:
        composite = "C"

    gaap_label = "GAAP loss / Negative" if gaap_score < 0 else "Positive" if gaap_score > 0 else "Mixed / unavailable"
    adjusted_label = "Positive" if adjusted_score > 0 else "Negative" if adjusted_score < 0 else "Unavailable"
    return {
        "grade": composite,
        "composite_fundamental_grade": composite,
        "growth_grade": _component_grade(growth_score),
        "gross_margin_grade": _component_grade(gross_score),
        "gaap_profitability_grade": _component_grade(gaap_score),
        "adjusted_profitability_grade": _component_grade(adjusted_score),
        "operating_profitability_grade": _component_grade(operating_score),
        "profitability_grade": "Mixed" if gaap_score < 0 and adjusted_score > 0 else _component_grade(gaap_score + adjusted_score),
        "valuation_grade": _component_grade(valuation_score),
        "balance_sheet_grade": _component_grade(balance_score),
        "cash_flow_grade": _component_grade(cash_score),
        "status": "available",
        "score": round(weighted, 2),
        "growth_score": growth_score,
        "gross_margin_score": gross_score,
        "gaap_profitability_score": gaap_score,
        "adjusted_profitability_score": adjusted_score,
        "valuation_score": valuation_score,
        "balance_sheet_score": balance_score,
        "cash_flow_score": cash_score,
        "gaap_profitability_label": gaap_label,
        "adjusted_profitability_label": adjusted_label,
        "profitability_summary": f"GAAP profitability: {gaap_label}; adjusted profitability: {adjusted_label}.",
        "warnings": warnings,
        "summary": "Composite grade separates growth, margin quality, GAAP profitability, adjusted profitability, valuation, balance sheet, and cash flow.",
    }


def _score_growth(revenue_growth: float | None, eps_growth: float | None) -> int:
    score = 0
    if revenue_growth is not None:
        score += 2 if revenue_growth > 0.15 else 1 if revenue_growth > 0 else -1
    if eps_growth is not None:
        score += 2 if eps_growth > 0.15 else 1 if eps_growth > 0 else -1
    return score


def _score_gaap_profitability(net_margin: float | None, operating_margin: float | None, roe: float | None, roa: float | None) -> int:
    values = [value for value in [net_margin, operating_margin, roe, roa] if value is not None]
    if not values:
        return 0
    if any(value < 0 for value in values):
        return -2
    return 2 if len(values) >= 2 and all(value > 0.05 for value in values[:2]) else 1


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
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
