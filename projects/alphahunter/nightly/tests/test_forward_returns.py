import unittest

from projects.alphahunter.nightly.backtest.forward_returns import calculate_forward_returns


class ForwardReturnsTests(unittest.TestCase):
    def test_forward_returns_use_completed_m6_outcomes_and_pending_windows(self):
        selection = {
            "candidate": {
                "ticker": "TEST",
                "selection_date": "2026-05-30",
                "selection_price": 10,
                "outcome_context": {
                    "outcome_windows": {
                        "one_week": {"return_value": 0.1, "target_price": 11, "target_price_date": "2026-06-05", "status": "complete"}
                    }
                },
            }
        }
        results = calculate_forward_returns(selection, {"one_week": 5, "one_month": 21})
        self.assertEqual("complete", results[0]["status"])
        self.assertAlmostEqual(0.0988, results[0]["forward_return"])
        self.assertGreater(results[0]["transaction_cost"], 0)
        self.assertEqual("pending", results[1]["status"])

    def test_forward_returns_handle_missing_price(self):
        selection = {"candidate": {"ticker": "TEST", "selection_date": "2026-05-30", "selection_price": None, "outcome_context": {}}}
        result = calculate_forward_returns(selection, {"one_week": 5})[0]
        self.assertEqual("unavailable", result["status"])
        self.assertIn("selection_price_missing", result["errors"])


if __name__ == "__main__":
    unittest.main()
