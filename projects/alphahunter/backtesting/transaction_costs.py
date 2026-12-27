"""Transaction cost calculations for simulated backtests."""

from __future__ import annotations

from backtest_types import TransactionCostRecord


def bps_amount(notional: float, bps: float) -> float:
    return abs(notional) * bps / 10000.0


def calculate_transaction_cost(notional: float, config: dict[str, float], *, include_slippage_cash: bool = False) -> TransactionCostRecord:
    """Cash costs for a simulated trade.

    Slippage is applied once to the execution price. It is recorded on the
    cost object for reporting, but it is not added again as a cash debit
    unless include_slippage_cash=True.
    """
    commission = float(config.get("commission_per_trade", 0)) + bps_amount(notional, float(config.get("commission_bps", 0)))
    slippage = bps_amount(notional, float(config.get("slippage_bps", 0)))
    market_impact = bps_amount(notional, float(config.get("market_impact_bps", 0)))
    cash_slippage = slippage if include_slippage_cash else 0.0
    return TransactionCostRecord(
        commission=commission,
        slippage=slippage,
        market_impact=market_impact,
        total_cost=commission + cash_slippage + market_impact,
    )
