import unittest

from projects.alphahunter.nightly.outcomes.signal_attribution import build_signal_attribution


class SignalAttributionTests(unittest.TestCase):
    def test_signal_attribution_groups_by_score_bucket(self):
        records = [{
            "selection": {"brain_v2_score": 82, "confidence": 0.8, "quality_status": "reasonable_candidate", "sector": "Technology", "tailwind_category": "datacenter"},
            "outcome": {"current_return": 0.05, "max_drawdown_since_selection": -0.02, "max_gain_since_selection": 0.08, "stayed_in_top_25": True},
        }]
        summary = build_signal_attribution(records)
        buckets = {(row["group_name"], row["bucket"]) for row in summary["groups"]}
        self.assertIn(("brain_v2_score_bucket", "80-90"), buckets)


if __name__ == "__main__":
    unittest.main()
