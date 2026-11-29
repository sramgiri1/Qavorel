import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, score_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from strategies.top_alpha_score_strategy import TopAlphaScoreStrategy


class TopAlphaScoreStrategyTests(unittest.TestCase):
    def test_top_alpha_score_strategy_selects_highest_scores(self):
        result = TopAlphaScoreStrategy().select(score_snapshots()[0]["records"], [], [], {"rebalance_date": "2023-01-31", "holding_count": 2, "max_position_weight": 0.1, "definition": {"selection_rules": {"min_confidence": 0.0}}})
        self.assertEqual(["MOCKE", "TEST"], result["selected_tickers"])


if __name__ == "__main__":
    unittest.main()
