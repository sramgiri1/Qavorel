import unittest

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.scoring import score_candidate


class ScoringTests(unittest.TestCase):
    def test_scoring_returns_zero_to_one_hundred(self):
        config = load_config()
        signals = {
            "revenue_growth": 0.32,
            "price_above_50dma": True,
            "price_above_200dma": True,
            "distance_from_52_week_high": -0.03,
            "price_return_3m": 0.18,
            "price_return_6m": 0.30,
            "relative_volume_30d": 1.6,
            "dollar_volume_change_30d_vs_90d": 0.12,
            "average_dollar_volume_30d": 15000000,
            "profit_margin": 0.08,
            "operating_margin": 0.12,
            "free_cash_flow": 12000000,
            "debt_to_equity": 0.8,
        }
        result = score_candidate(signals, {"score": 10}, -2, 0.9, config)
        self.assertGreaterEqual(result["final_score"], 0)
        self.assertLessEqual(result["final_score"], 100)
        self.assertEqual(0.9, result["confidence"])

    def test_missing_growth_uses_neutral_placeholder(self):
        result = score_candidate({}, {"score": 0}, 0, 0.7, load_config())
        self.assertEqual(8, result["growth_score"])


if __name__ == "__main__":
    unittest.main()

