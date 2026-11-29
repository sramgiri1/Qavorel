import unittest

from projects.alphahunter.nightly.alerts.alert_config import load_alert_config
from projects.alphahunter.nightly.alerts.alert_rules import run_alert_rules
from projects.alphahunter.nightly.tests.alert_test_helpers import alert_context


class AlertRulesTests(unittest.TestCase):
    def setUp(self):
        self.config = load_alert_config()

    def _types(self, context):
        return {alert["alert_type"] for alert in run_alert_rules([context], self.config, "2026-05-31T00:00:00Z")}

    def test_high_score_and_strong_new_entrant_alerts_trigger(self):
        self.assertIn("high_score_new_entrant", self._types(alert_context(brain_v2_score=86)))
        self.assertIn("strong_new_entrant", self._types(alert_context(brain_v2_score=74)))

    def test_score_and_rank_surge_alerts_trigger(self):
        types = self._types(alert_context(score_change=12, rank_change=15))
        self.assertIn("score_surge", types)
        self.assertIn("rank_surge", types)

    def test_breakout_volume_confirmed_and_confirmed_watchlist_trigger(self):
        types = self._types(alert_context(bucket_names=["confirmed_watchlist", "breakout_watch", "volume_surge_watch"]))
        self.assertIn("breakout_confirmed", types)
        self.assertIn("volume_surge", types)
        self.assertIn("confirmed_watchlist_entry", types)

    def test_earnings_risk_data_weak_outcome_and_review_queue_trigger(self):
        types = self._types(alert_context(bucket_names=["upcoming_earnings_watch", "high_risk", "data_issue_candidates", "weak_outcome_candidates"], risk_flags=["low_liquidity", "high_debt_to_equity", "provider_conflict"]))
        self.assertIn("upcoming_earnings_soon", types)
        self.assertIn("risk_worsened", types)
        self.assertIn("data_quality_issue", types)
        self.assertIn("weak_outcome_detected", types)
        self.assertIn("review_queue_priority", types)

    def test_dropped_sharply_alert_triggers(self):
        types = self._types(alert_context(bucket_names=["dropped_from_top_25"], previous_rank=4, score_change=-12, dropped_from_top_25=True))
        self.assertIn("dropped_sharply", types)

    def test_catalyst_alerts_trigger(self):
        context = alert_context(bucket_names=["breakout_watch"], relative_volume_30d=2.1)
        context["catalysts"] = [
            {
                "category": "customer_win_contract",
                "sentiment_label": "positive",
                "relevance_score": 0.8,
                "materiality_score": 0.7,
                "catalyst_score_impact": 4,
                "risk_score_impact": 0,
                "manual_review_required": True,
            }
        ]
        types = self._types(context)
        self.assertIn("positive_catalyst_detected", types)
        self.assertIn("catalyst_plus_volume", types)
        self.assertIn("catalyst_plus_breakout", types)
        self.assertIn("manual_news_review_required", types)


if __name__ == "__main__":
    unittest.main()
