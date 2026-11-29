import unittest

from projects.alphahunter.nightly.outcomes.tailwind_outcome_analysis import build_tailwind_outcome_summary


class TailwindOutcomeAnalysisTests(unittest.TestCase):
    def test_tailwind_outcome_analysis_groups_by_category(self):
        records = [{
            "selection": {"tailwind_category": "datacenter"},
            "outcome": {"ticker": "TEST", "current_return": 0.05, "max_gain_since_selection": 0.08, "max_drawdown_since_selection": -0.02},
        }]
        summary = build_tailwind_outcome_summary(records, minimum_sample_size=5)
        self.assertEqual("datacenter", summary["tailwinds"][0]["tailwind_category"])
        self.assertTrue(summary["tailwinds"][0]["low_sample_size"])


if __name__ == "__main__":
    unittest.main()
