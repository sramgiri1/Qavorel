"""Paper-order eligibility that the research universe does not enforce.

Core watchlist construction excludes S&P 500 names below $20, but those names
can still appear in later sections such as Market Ready Setup. The paper order
step applies the same S&P price floor regardless of source section. Non-S&P
names keep the emerging-leader rule.
"""

from __future__ import annotations

from typing import Any

from projects.alphahunter.nightly.core_watchlist.eligibility import CORE_DEFAULTS
from projects.alphahunter.nightly.core_watchlist.sp500_constituents import load_sp500_constituents

SP500_MINIMUM_PRICE = float(CORE_DEFAULTS["minimum_price"])


def sp500_ticker_set() -> set[str]:
    constituents, _meta = load_sp500_constituents({})
    return {str(item.ticker or "").upper() for item in constituents if item.ticker}


def is_sp500_ticker(ticker: str) -> bool:
    return str(ticker or "").upper() in sp500_ticker_set()


def paper_order_price_blockers(ticker: str, price: Any) -> list[str]:
    """Reject S&P 500 paper orders below the core $20 minimum."""

    if not is_sp500_ticker(ticker):
        return []
    try:
        if price in {None, ""}:
            return []
        value = float(price)
    except (TypeError, ValueError):
        return []
    if value < SP500_MINIMUM_PRICE:
        return ["price_below_minimum"]
    return []
