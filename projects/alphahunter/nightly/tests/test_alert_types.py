import unittest

from projects.alphahunter.nightly.alerts.alert_types import AlertRecord


class AlertTypesTests(unittest.TestCase):
    def test_alert_record_serializes(self):
        record = AlertRecord(
            alert_id="TEST_high_score_new_entrant_2026-05-31",
            alert_type="high_score_new_entrant",
            ticker="TEST",
            company_name="Test Systems",
            generated_at="2026-05-31T00:00:00Z",
            severity="important",
            priority_score=88,
            title="New high-score entrant",
            summary="TEST: New high-score entrant.",
            reason="New entrant with high score.",
            supporting_fields={},
            current_rank=1,
            previous_rank=None,
            brain_v2_score=88,
            previous_brain_v2_score=None,
            score_change=0,
            confidence=0.8,
            data_quality=0.8,
            risk_flags=[],
            bucket_names=["new_entrants"],
            outcome_context={},
            source_paths={},
            recommended_review_action="review_report",
        )
        self.assertEqual("TEST", record.to_dict()["ticker"])


if __name__ == "__main__":
    unittest.main()
