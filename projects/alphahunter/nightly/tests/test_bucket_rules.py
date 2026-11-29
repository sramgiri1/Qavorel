import unittest

from projects.alphahunter.nightly.triage.bucket_rules import apply_bucket_rules
from projects.alphahunter.nightly.triage.triage_config import load_triage_config
from projects.alphahunter.nightly.tests.triage_test_helpers import triage_candidate


class BucketRulesTests(unittest.TestCase):
    def setUp(self):
        self.config = load_triage_config()

    def test_all_primary_bucket_rules_work(self):
        buckets = apply_bucket_rules(triage_candidate(), self.config)
        self.assertIn("new_entrants", buckets)
        self.assertIn("rising_candidates", buckets)
        self.assertIn("confirmed_watchlist", buckets)
        self.assertIn("breakout_watch", buckets)
        self.assertIn("volume_surge_watch", buckets)
        self.assertIn("upcoming_earnings_watch", buckets)

    def test_review_risk_weak_dropped_data_and_cooling_rules_work(self):
        candidate = triage_candidate(
            is_new_entrant=False,
            quality_status="high_risk",
            risk_flags=["negative_free_cash_flow", "high_debt_to_equity", "provider_conflict"],
            missing_data=["missing_fundamentals"],
            data_quality=0.4,
            outcome_context={"current_return": -0.1, "max_drawdown_since_selection": -0.2},
            dropped_from_top_25=True,
            brain_score_change=-8,
            rank_change=-10,
        )
        buckets = apply_bucket_rules(candidate, self.config)
        self.assertIn("needs_review", buckets)
        self.assertIn("high_risk", buckets)
        self.assertIn("weak_outcome_candidates", buckets)
        self.assertIn("dropped_from_top_25", buckets)
        self.assertIn("data_issue_candidates", buckets)
        self.assertIn("cooling_off", buckets)

    def test_catalyst_watch_rule_works(self):
        candidate = triage_candidate(
            catalysts=[
                {
                    "category": "customer_win_contract",
                    "catalyst_score_impact": 4,
                    "risk_score_impact": 0,
                    "relevance_score": 0.8,
                    "materiality_score": 0.7,
                }
            ]
        )
        buckets = apply_bucket_rules(candidate, self.config)
        self.assertIn("catalyst_watch", buckets)


if __name__ == "__main__":
    unittest.main()
