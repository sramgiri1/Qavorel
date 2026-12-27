import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, benchmark_prices, config, price_history, score_snapshots, signal_snapshots, universe_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from portfolio_simulator import PortfolioSimulator
from strategy_registry import build_default_strategy_registry


class PortfolioSimulatorTests(unittest.TestCase):
    def simulator(self, price_data=None):
        return PortfolioSimulator(
            strategy_name="top_alpha_score",
            registry=build_default_strategy_registry(),
            config=config(),
            universe_snapshots=universe_snapshots(),
            signal_snapshots=signal_snapshots(),
            score_snapshots=score_snapshots(),
            price_history=price_data or price_history(),
            benchmark_prices=benchmark_prices(),
            rebalance_dates=["2023-01-31", "2023-02-28", "2023-03-31"],
        )

    def test_portfolio_simulator_creates_trades_and_equity_curve(self):
        result = self.simulator().run()
        self.assertTrue(result["trades"])
        self.assertTrue(result["equity_curve"])

    def test_portfolio_simulator_handles_cash_drag(self):
        result = self.simulator().run()
        self.assertTrue(any(point["cash_percentage"] > 0 for point in result["equity_curve"]))

    def test_portfolio_simulator_handles_missing_rebalance_price(self):
        prices = price_history()
        prices["TEST"] = [record for record in prices["TEST"] if record["date"] != "2023-01-31"]
        result = self.simulator(prices).run()
        self.assertTrue(any("missing executable open" in warning or "Cash-settled" in warning or "Skipped" in warning for warning in result["warnings"]))
        self.assertFalse(any("next available price" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
