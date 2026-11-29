import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, score_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from strategies.score_threshold_strategy import ScoreThresholdStrategy


class ScoreThresholdStrategyTests(unittest.TestCase):
    def test_score_threshold_strategy_respects_score_threshold(self):
        result = ScoreThresholdStrategy().select(score_snapshots()[0]["records"], [], [], {"rebalance_date": "2023-01-31", "holding_count": 10, "max_position_weight": 0.1, "definition": {"selection_rules": {"min_score": 80, "min_confidence": 0.0}}})
        self.assertEqual(["MOCKE", "TEST"], result["selected_tickers"])


if __name__ == "__main__":
    unittest.main()
