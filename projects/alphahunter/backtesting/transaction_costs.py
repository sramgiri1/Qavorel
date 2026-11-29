"""Transaction cost calculations for simulated backtests."""

from __future__ import annotations

from backtest_types import TransactionCostRecord


def bps_amount(notional: float, bps: float) -> float:
    return abs(notional) * bps / 10000.0


def calculate_transaction_cost(notional: float, config: dict[str, float]) -> TransactionCostRecord:
    commission = float(config.get("commission_per_trade", 0)) + bps_amount(notional, float(config.get("commission_bps", 0)))
    slippage = bps_amount(notional, float(config.get("slippage_bps", 0)))
    market_impact = bps_amount(notional, float(config.get("market_impact_bps", 0)))
    return TransactionCostRecord(
        commission=commission,
        slippage=slippage,
        market_impact=market_impact,
        total_cost=commission + slippage + market_impact,
    )
