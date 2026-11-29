import unittest

from projects.alphahunter.nightly.outcomes.risk_outcome_analysis import build_risk_outcome_summary


class RiskOutcomeAnalysisTests(unittest.TestCase):
    def test_risk_outcome_analysis_groups_by_risk_flag(self):
        records = [{
            "selection": {"risk_flags": ["high_debt"]},
            "outcome": {"current_return": -0.05, "max_drawdown_since_selection": -0.1},
        }]
        summary = build_risk_outcome_summary(records, minimum_sample_size=5)
        self.assertEqual("high_debt", summary["risk_flags"][0]["risk_flag"])
        self.assertTrue(summary["risk_flags"][0]["low_sample_size"])


if __name__ == "__main__":
    unittest.main()
