from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_fundamental_grading import grade_ticker_fundamentals


def test_negative_gaap_margins_prevent_profitability_grade_a():
    grade = grade_ticker_fundamentals(
        {
            "status": "available",
            "revenue_growth": 0.3,
            "gross_margin": 0.78,
            "operating_margin": -0.07,
            "net_margin": -0.05,
            "return_on_equity": -0.04,
            "return_on_assets": -0.02,
            "adjusted_ebitda": 10_000_000,
            "price_to_sales": 9.5,
            "free_cash_flow": -1_000_000,
        }
    )
    assert grade["gross_margin_grade"] == "A"
    assert grade["gaap_profitability_grade"] != "A"
    assert grade["profitability_grade"] == "Mixed"
    assert grade["composite_fundamental_grade"] != "A"
    assert "GAAP loss" in grade["profitability_summary"]
