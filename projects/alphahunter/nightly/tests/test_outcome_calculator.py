import unittest

from projects.alphahunter.nightly.outcomes.outcome_calculator import calculate_candidate_outcome
from projects.alphahunter.nightly.outcomes.price_tracker import PriceTracker
from projects.alphahunter.nightly.tests.outcome_test_helpers import price_rows, sample_candidate


class OutcomeCalculatorTests(unittest.TestCase):
    def test_calculator_computes_returns_windows_and_drawdowns(self):
        tracker = PriceTracker(price_data={"TEST": price_rows(start=10, count=8)})
        selection = {
            "selection_id": "TEST_2026-05-30_01",
            "ticker": "TEST",
            "company_name": "TEST Systems",
            "selection_date": "2026-05-30",
            "selection_rank": 1,
            "brain_v2_score": 80,
            "quality_status": "reasonable_candidate",
            "risk_flags": [],
            "selection_price": 10.0,
            "selection_price_date": "2026-05-29",
        }
        current = {"rank": 1, "candidate": sample_candidate()}
        outcome = calculate_candidate_outcome(selection, current, tracker.get_price_series("TEST"), {"one_day": 1, "one_week": 5}, "2026-06-07T12:00:00Z")
        self.assertAlmostEqual(0.1, outcome.outcome_windows["one_day"]["return_value"])
        self.assertEqual("complete", outcome.outcome_windows["one_week"]["status"])
        self.assertAlmostEqual(0.7, outcome.current_return)
        self.assertAlmostEqual(0.7, outcome.max_gain_since_selection)

    def test_calculator_marks_pending_and_dropped(self):
        selection = {
            "selection_id": "TEST_2026-05-30_01",
            "ticker": "TEST",
            "company_name": "TEST Systems",
            "selection_date": "2026-05-30",
            "selection_rank": 1,
            "brain_v2_score": 80,
            "quality_status": "reasonable_candidate",
            "risk_flags": [],
            "selection_price": 10.0,
            "selection_price_date": "2026-05-29",
        }
        series = PriceTracker(price_data={"TEST": price_rows(count=1)}).get_price_series("TEST")
        outcome = calculate_candidate_outcome(selection, None, series, {"one_day": 1}, "2026-05-30T12:00:00Z")
        self.assertEqual("pending", outcome.outcome_windows["one_day"]["status"])
        self.assertTrue(outcome.dropped_from_top_25)


if __name__ == "__main__":
    unittest.main()
