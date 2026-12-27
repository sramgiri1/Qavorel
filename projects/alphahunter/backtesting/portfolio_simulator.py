"""Portfolio simulation for AlphaHunter fixture/file backtests."""

from __future__ import annotations

from typing import Any

from benchmark_comparison import compare_to_benchmark
from performance_metrics import annual_returns, calculate_metrics, monthly_returns
from point_in_time import filter_available_scores, filter_available_signals, filter_available_universe
from portfolio_accounting import (
    calculate_cash_after_trades,
    calculate_portfolio_value,
    calculate_target_shares,
    calculate_trade_quantity,
    handle_missing_price,
    mark_to_market,
    next_session_date,
    session_open_price,
    update_positions,
)
from slippage_model import apply_slippage_to_price
from transaction_costs import calculate_transaction_cost


def _price_on_date(price_history: dict[str, list[dict[str, Any]]], ticker: str, date: str) -> float | None:
    for record in price_history.get(ticker, []):
        if record["date"] == date:
            return float(record.get("adjusted_close") or record["close"])
    return None


def _prices_for_date(price_history: dict[str, list[dict[str, Any]]], tickers: set[str], date: str) -> dict[str, float]:
    prices = {}
    for ticker in tickers:
        price = _price_on_date(price_history, ticker, date)
        if price is not None:
            prices[ticker] = price
    return prices


def _price_calendar(price_history: dict[str, list[dict[str, Any]]]) -> list[str]:
    dates = set()
    for records in price_history.values():
        dates.update(record["date"] for record in records)
    return sorted(dates)


class PortfolioSimulator:
    def __init__(
        self,
        *,
        strategy_name: str,
        registry: Any,
        config: dict[str, Any],
        universe_snapshots: list[dict[str, Any]],
        signal_snapshots: list[dict[str, Any]],
        score_snapshots: list[dict[str, Any]],
        price_history: dict[str, list[dict[str, Any]]],
        benchmark_prices: list[dict[str, Any]],
        rebalance_dates: list[str],
    ) -> None:
        self.strategy_name = strategy_name
        self.registry = registry
        self.config = config
        self.universe_snapshots = universe_snapshots
        self.signal_snapshots = signal_snapshots
        self.score_snapshots = score_snapshots
        self.price_history = price_history
        self.benchmark_prices = benchmark_prices
        self.rebalance_dates = rebalance_dates
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.calendar = _price_calendar(price_history)

    def run(self) -> dict[str, Any]:
        cash = float(self.config["initial_capital"])
        positions: dict[str, dict[str, Any]] = {}
        trades: list[dict[str, Any]] = []
        holdings_by_rebalance: list[dict[str, Any]] = []
        equity_curve: list[dict[str, Any]] = []
        total_transaction_costs = 0.0
        pending: dict[str, Any] | None = None

        for rebalance_date in self.rebalance_dates:
            if pending is not None:
                cash, positions, executed = self._execute_pending(pending, cash, positions)
                trades.extend(executed)
                total_transaction_costs += sum(trade["cost"] for trade in executed)
                pending = None

            current_tickers = set(positions)
            prices = _prices_for_date(self.price_history, current_tickers, rebalance_date)
            marked_positions = mark_to_market(positions, prices)
            portfolio_value = calculate_portfolio_value(cash, marked_positions, prices)

            available_universe = filter_available_universe(self.universe_snapshots, rebalance_date)
            available_signals = filter_available_signals(self.signal_snapshots, rebalance_date)
            available_scores = filter_available_scores(self.score_snapshots, rebalance_date)
            context = {
                "rebalance_date": rebalance_date,
                "holding_count": int(self.config["holding_count"]),
                "max_position_weight": float(self.config["max_position_weight"]),
            }
            selection = self.registry.run_strategy(self.strategy_name, available_scores, available_signals, available_universe, context)
            execution_date = next_session_date(rebalance_date, self.calendar)
            pending = {
                "signal_date": rebalance_date,
                "execution_date": execution_date,
                "portfolio_value": portfolio_value,
                "target_weights": selection["weights"],
                "selected_tickers": selection["selected_tickers"],
            }
            holdings_by_rebalance.append(
                {
                    "date": rebalance_date,
                    "positions": marked_positions,
                    "cash": cash,
                    "selected_tickers": selection["selected_tickers"],
                    "execution_date": execution_date,
                    "execution": "next_session_open",
                }
            )
            equity_curve.append(self._equity_point(rebalance_date, portfolio_value, cash, marked_positions))

        if pending is not None:
            cash, positions, executed = self._execute_pending(pending, cash, positions)
            trades.extend(executed)
            total_transaction_costs += sum(trade["cost"] for trade in executed)

        recorded = {point["date"] for point in equity_curve}
        for date in self.calendar:
            if date in recorded:
                prices = _prices_for_date(self.price_history, set(positions), date)
                positions = mark_to_market(positions, prices)
                continue
            if self.rebalance_dates and date <= self.rebalance_dates[0]:
                continue
            prices = _prices_for_date(self.price_history, set(positions), date)
            positions = mark_to_market(positions, prices)
            total_value = calculate_portfolio_value(cash, positions, prices)
            equity_curve.append(self._equity_point(date, total_value, cash, positions))

        equity_curve.sort(key=lambda item: item["date"])
        if not equity_curve:
            equity_curve.append({"date": self.config["start_date"], "value": self.config["initial_capital"], "cash": self.config["initial_capital"], "cash_percentage": 1.0, "exposure": 0.0})

        metrics = calculate_metrics(equity_curve, trades, holdings_by_rebalance)
        benchmark = compare_to_benchmark(equity_curve, self.benchmark_prices, self.config["initial_capital"], self.config["benchmark_symbol"])
        return {
            "strategy_name": self.strategy_name,
            "start_date": equity_curve[0]["date"],
            "end_date": equity_curve[-1]["date"],
            "initial_capital": self.config["initial_capital"],
            "final_value": equity_curve[-1]["value"],
            "total_return": metrics.get("total_return", 0.0),
            "cagr": metrics.get("cagr", 0.0),
            "volatility": metrics.get("volatility", 0.0),
            "sharpe_ratio": metrics.get("sharpe_ratio"),
            "sortino_ratio": metrics.get("sortino_ratio"),
            "max_drawdown": metrics.get("max_drawdown", 0.0),
            "win_rate": metrics.get("win_rate", 0.0),
            "average_winner": metrics.get("average_winner"),
            "average_loser": metrics.get("average_loser"),
            "alpha_vs_benchmark": benchmark["alpha_vs_benchmark"],
            "beta_vs_benchmark": benchmark["beta_vs_benchmark"],
            "information_ratio": benchmark["information_ratio"],
            "turnover": metrics.get("turnover", 0.0),
            "average_holding_period": metrics.get("average_holding_period"),
            "trade_count": len(trades),
            "transaction_costs_total": total_transaction_costs,
            "equity_curve": equity_curve,
            "trades": trades,
            "holdings_by_rebalance": holdings_by_rebalance,
            "monthly_returns": monthly_returns(equity_curve),
            "annual_returns": annual_returns(equity_curve),
            "warnings": self.warnings,
            "errors": self.errors,
            "execution_assumption": "next_session_open",
        }

    def _execute_pending(
        self,
        pending: dict[str, Any],
        cash: float,
        positions: dict[str, dict[str, Any]],
    ) -> tuple[float, dict[str, dict[str, Any]], list[dict[str, Any]]]:
        execution_date = pending.get("execution_date")
        if not execution_date:
            self.warnings.append(f"No next session after {pending.get('signal_date')}; rebalance held in cash.")
            return cash, positions, []
        rebalance_trades = self._create_trades(
            str(pending["signal_date"]),
            str(execution_date),
            float(pending["portfolio_value"]),
            positions,
            pending["target_weights"],
        )
        cash = calculate_cash_after_trades(cash, rebalance_trades)
        positions = update_positions(positions, rebalance_trades)
        return cash, positions, rebalance_trades

    def _create_trades(
        self,
        signal_date: str,
        execution_date: str,
        portfolio_value: float,
        positions: dict[str, dict[str, Any]],
        target_weights: dict[str, float],
    ) -> list[dict[str, Any]]:
        trades = []
        target_tickers = set(target_weights)
        for ticker in sorted(set(positions) | target_tickers):
            price = session_open_price(ticker, execution_date, self.price_history)
            if price is None:
                missing_price, _ = handle_missing_price(ticker, execution_date, self.price_history)
                if missing_price is None:
                    current_shares = positions.get(ticker, {}).get("shares", 0.0)
                    if current_shares:
                        last_price = float(positions.get(ticker, {}).get("last_price") or 0.0)
                        if last_price > 0:
                            action = "close"
                            execution_price = apply_slippage_to_price(last_price, float(self.config["transaction_costs"].get("slippage_bps", 10)), action)
                            quantity = -current_shares
                            notional = quantity * execution_price
                            costs = calculate_transaction_cost(notional, self.config["transaction_costs"]).total_cost
                            trades.append(
                                {
                                    "timestamp": execution_date,
                                    "signal_date": signal_date,
                                    "ticker": ticker,
                                    "quantity": quantity,
                                    "price": execution_price,
                                    "cost": costs,
                                    "action": "cash_settle_missing",
                                    "notional": notional,
                                }
                            )
                            self.warnings.append(f"Cash-settled missing/delisted {ticker} on {execution_date} at last known price.")
                        else:
                            self.warnings.append(f"Skipped {ticker} on {execution_date}; missing price and no last mark.")
                    else:
                        self.warnings.append(f"Skipped {ticker} on {execution_date}; missing executable open and no future-price fill.")
                    continue
                price = missing_price
            target_value = portfolio_value * target_weights.get(ticker, 0.0)
            target_shares = calculate_target_shares(target_value, price, self.config.get("allow_fractional_shares", True))
            current_shares = positions.get(ticker, {}).get("shares", 0.0)
            quantity = calculate_trade_quantity(current_shares, target_shares)
            if abs(quantity) < 1e-9:
                continue
            action = "open" if current_shares == 0 and quantity > 0 else "increase" if quantity > 0 else "close" if target_shares == 0 else "reduce"
            execution_price = apply_slippage_to_price(price, float(self.config["transaction_costs"].get("slippage_bps", 10)), action)
            notional = quantity * execution_price
            costs = calculate_transaction_cost(notional, self.config["transaction_costs"]).total_cost
            trades.append(
                {
                    "timestamp": execution_date,
                    "signal_date": signal_date,
                    "ticker": ticker,
                    "quantity": quantity,
                    "price": execution_price,
                    "cost": costs,
                    "action": action,
                    "notional": notional,
                    "execution": "next_session_open",
                }
            )
        return trades

    def _equity_point(self, date: str, value: float, cash: float, positions: dict[str, dict[str, Any]]) -> dict[str, Any]:
        cash_percentage = cash / value if value else 0.0
        return {
            "date": date,
            "value": value,
            "cash": cash,
            "cash_percentage": cash_percentage,
            "exposure": 1 - cash_percentage,
            "position_count": len(positions),
        }
