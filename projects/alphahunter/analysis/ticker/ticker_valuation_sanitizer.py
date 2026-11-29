"""Sanitize non-meaningful valuation multiples for ticker analysis."""

from __future__ import annotations

from typing import Any


def sanitize_valuation_metrics(fundamentals: dict[str, Any]) -> dict[str, Any]:
    out = dict(fundamentals or {})
    non_meaningful: list[str] = list(out.get("non_meaningful_metrics") or [])
    labels: dict[str, str] = dict(out.get("valuation_display_labels") or {})

    trailing_eps = _num(out.get("trailing_eps"))
    forward_eps = _num(out.get("forward_eps"))
    eps_growth = _num(out.get("eps_growth"))
    ebitda = _num(out.get("ebitda") or out.get("adjusted_ebitda"))
    ev_ebitda = _num(out.get("enterprise_to_ebitda"))
    fcf = _num(out.get("free_cash_flow"))

    if trailing_eps is None or trailing_eps <= 0:
        out["trailing_pe"] = None
        labels["trailing_pe"] = "n/m"
        non_meaningful.append("trailing_pe")
    if forward_eps is None or forward_eps <= 0:
        out["forward_pe"] = None
        labels["forward_pe"] = "n/m"
        non_meaningful.append("forward_pe")
    if eps_growth is None or eps_growth <= 0:
        out["peg"] = None
        labels["peg"] = "n/m"
        non_meaningful.append("peg")
    if ev_ebitda is not None and ev_ebitda < 0:
        out["enterprise_to_ebitda"] = None
        labels["enterprise_to_ebitda"] = "n/m"
        non_meaningful.append("enterprise_to_ebitda")
    elif ebitda is not None and ebitda <= 0:
        out["enterprise_to_ebitda"] = None
        labels["enterprise_to_ebitda"] = "n/m"
        non_meaningful.append("enterprise_to_ebitda")
    elif out.get("adjusted_ebitda") is not None and out.get("enterprise_to_ebitda") is not None:
        labels["enterprise_to_ebitda"] = "EV/Adjusted EBITDA"
    if fcf is None or fcf <= 0:
        out["price_to_free_cash_flow"] = None
        labels["price_to_free_cash_flow"] = "n/m"
        non_meaningful.append("price_to_free_cash_flow")

    debt_equity = _num(out.get("debt_to_equity"))
    if debt_equity is not None:
        if abs(debt_equity) > 10:
            out["debt_to_equity_display"] = f"{debt_equity / 100:.3f}x ({debt_equity:.1f}%)"
            out["debt_to_equity_unit"] = "provider_percent"
        else:
            out["debt_to_equity_display"] = f"{debt_equity:.3f}x"
            out["debt_to_equity_unit"] = "ratio"
    else:
        labels["debt_to_equity"] = "unavailable"

    out["valuation_display_labels"] = labels
    out["non_meaningful_metrics"] = sorted(set(non_meaningful))
    return out


def display_metric(fundamentals: dict[str, Any], key: str) -> Any:
    labels = fundamentals.get("valuation_display_labels") if isinstance(fundamentals.get("valuation_display_labels"), dict) else {}
    if key == "debt_to_equity":
        return fundamentals.get("debt_to_equity_display") or labels.get(key) or fundamentals.get(key)
    return labels.get(key) or fundamentals.get(key)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number
