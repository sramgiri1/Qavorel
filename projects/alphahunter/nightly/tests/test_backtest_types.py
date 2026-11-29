import unittest

from projects.alphahunter.nightly.backtest.backtest_types import BacktestCandidate, CandidateForwardReturn


class BacktestTypesTests(unittest.TestCase):
    def test_backtest_types_serialize(self):
        candidate = BacktestCandidate("TEST", "Test", "2026-05-30", 1, 80, 70, 0.8, 0.9, "reasonable_candidate", "Technology", "Software", "datacenter")
        self.assertEqual("TEST", candidate.to_dict()["ticker"])
        forward = CandidateForwardReturn("TEST", "2026-05-30", "one_week", 5, 10, 11, "2026-06-05", 0.1, 0.02, 0.08, "complete")
        self.assertEqual(0.08, forward.to_dict()["excess_return"])


if __name__ == "__main__":
    unittest.main()
