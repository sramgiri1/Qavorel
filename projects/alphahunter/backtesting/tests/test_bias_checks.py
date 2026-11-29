import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BACKTESTING_DIR, benchmark_prices, price_history, score_snapshots

sys.path.insert(0, str(BACKTESTING_DIR))
from bias_checks import check_lookahead_bias, check_missing_delisted_symbols, check_stale_score_data, check_survivorship_bias


class BiasChecksTests(unittest.TestCase):
    def test_lookahead_bias_check_detects_future_data_leakage(self):
        result = check_lookahead_bias([{"ticker": "TEST", "available_at": "2023-02-01"}], "2023-01-31")
        self.assertEqual("failed", result.status)

    def test_survivorship_bias_warning_works(self):
        snapshots = [
            {"snapshot_date": "2023-01-31", "available_at": "2023-01-31", "records": [{"ticker": "TEST"}]},
            {"snapshot_date": "2023-02-28", "available_at": "2023-02-28", "records": [{"ticker": "TEST"}]},
        ]
        self.assertEqual("warning", check_survivorship_bias(snapshots).status)

    def test_missing_delisted_symbol_and_stale_score_warning_work(self):
        delisted = check_missing_delisted_symbols({"MOCKE"}, price_history(), "2023-06-30")
        stale = check_stale_score_data(score_snapshots()[2]["records"], "2023-04-28")
        self.assertEqual("warning", delisted.status)
        self.assertEqual("warning", stale.status)


if __name__ == "__main__":
    unittest.main()
