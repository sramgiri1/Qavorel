import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, score_snapshots, universe_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from point_in_time import assert_no_future_selection_data, filter_available_scores, filter_available_universe


class PointInTimeTests(unittest.TestCase):
    def test_filter_excludes_future_data(self):
        future = [{"ticker": "TEST", "available_at": "2023-03-01", "generated_at": "2023-03-01"}]
        self.assertTrue(assert_no_future_selection_data(future, "2023-02-28"))

    def test_filters_include_only_available_data(self):
        scores = filter_available_scores(score_snapshots(), "2023-02-28")
        universe = filter_available_universe(universe_snapshots(), "2023-02-28")
        self.assertTrue(scores)
        self.assertTrue(universe)
        self.assertTrue(all(record["available_at"] <= "2023-02-28" for record in scores))


if __name__ == "__main__":
    unittest.main()
