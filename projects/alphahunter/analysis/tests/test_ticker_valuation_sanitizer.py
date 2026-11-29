from __future__ import annotations

from projects.alphahunter.analysis.ticker.ticker_valuation_sanitizer import display_metric, sanitize_valuation_metrics


def test_invalid_multiples_display_not_meaningful():
    sanitized = sanitize_valuation_metrics(
        {
            "status": "available",
            "trailing_eps": -0.4,
            "forward_eps": None,
            "eps_growth": None,
            "enterprise_to_ebitda": -12.0,
            "free_cash_flow": -100,
            "debt_to_equity": 8.432,
        }
    )
    assert display_metric(sanitized, "trailing_pe") == "n/m"
    assert display_metric(sanitized, "forward_pe") == "n/m"
    assert display_metric(sanitized, "peg") == "n/m"
    assert display_metric(sanitized, "enterprise_to_ebitda") == "n/m"
    assert sanitized["debt_to_equity_unit"] == "ratio"


def test_debt_to_equity_percent_has_unit():
    sanitized = sanitize_valuation_metrics({"status": "available", "debt_to_equity": 84.32})
    assert "0.843x" in display_metric(sanitized, "debt_to_equity")
    assert sanitized["debt_to_equity_unit"] == "provider_percent"
