import unittest

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.risk import build_risk_flags


class RiskTests(unittest.TestCase):
    def test_risk_penalties_work(self):
        signals = {
            "price_above_200dma": False,
            "price_return_1m": -0.05,
            "distance_from_52_week_high": -0.35,
            "average_dollar_volume_30d": 1000000,
            "market_cap": 100000000,
            "free_cash_flow": -100,
            "debt_to_equity": 3.0,
            "price_history_days": 80,
        }
        flags, missing, penalty, confidence = build_risk_flags(signals, load_config())
        self.assertIn("price_below_200dma", flags)
        self.assertIn("low_liquidity", flags)
        self.assertIn("insufficient_price_history", flags)
        self.assertGreaterEqual(penalty, -20)
        self.assertLess(confidence, 1.0)


if __name__ == "__main__":
    unittest.main()

