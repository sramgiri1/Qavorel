import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, score_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from strategies.top_low_risk_alpha_strategy import TopLowRiskAlphaStrategy


class LowRiskAlphaStrategyTests(unittest.TestCase):
    def test_low_risk_alpha_strategy_respects_risk_penalty_threshold(self):
        result = TopLowRiskAlphaStrategy().select(score_snapshots()[0]["records"], [], [], {"rebalance_date": "2023-01-31", "holding_count": 10, "max_position_weight": 0.1, "definition": {"selection_rules": {"min_score": 70, "min_confidence": 0.0, "min_risk_penalty": -5}}})
        self.assertNotIn("MOCKD", result["selected_tickers"])
        self.assertIn("TEST", result["selected_tickers"])


if __name__ == "__main__":
    unittest.main()
