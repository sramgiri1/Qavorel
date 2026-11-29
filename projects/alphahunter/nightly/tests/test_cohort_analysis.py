import unittest

from projects.alphahunter.nightly.outcomes.cohort_analysis import build_cohort_summaries


class CohortAnalysisTests(unittest.TestCase):
    def test_cohort_analysis_creates_summary(self):
        records = [{
            "selection": {"brain_v2_score": 80, "confidence": 0.8},
            "outcome": {
                "selection_date": "2026-05-30",
                "ticker": "TEST",
                "current_return": 0.1,
                "max_gain_since_selection": 0.2,
                "max_drawdown_since_selection": -0.05,
                "outcome_windows": {"one_day": {"status": "complete", "return_value": 0.1}},
            },
        }]
        summary = build_cohort_summaries(records, {"analysis": {"winner_threshold": 0.0}})
        self.assertEqual(1, summary["cohort_count"])
        self.assertEqual(1.0, summary["cohorts"][0]["one_day_hit_rate"])


if __name__ == "__main__":
    unittest.main()
