import unittest

from projects.alphahunter.nightly.outcomes.outcome_types import CandidateSelection, OutcomeWindow


class OutcomeTypesTests(unittest.TestCase):
    def test_outcome_types_serialize(self):
        window = OutcomeWindow("one_day", 1, status="pending")
        self.assertEqual("pending", window.to_dict()["status"])
        selection = CandidateSelection(
            selection_id="TEST_2026-05-30_01",
            ticker="TEST",
            company_name="Test",
            selection_date="2026-05-30",
            selection_timestamp="2026-05-30T12:00:00Z",
            selection_rank=1,
            brain_v2_score=80,
            base_score=75,
            confidence=0.8,
            quality_status="reasonable_candidate",
            sector="Technology",
            industry="Software",
            tailwind_category="datacenter",
            risk_flags=[],
            missing_data=[],
            positive_drivers=[],
            negative_drivers=[],
            provider_quality_band="high",
            source_report_path="report.json",
            selection_price=10.0,
            selection_price_date="2026-05-29",
            selection_price_provider="mock",
        )
        self.assertEqual("TEST", selection.to_dict()["ticker"])


if __name__ == "__main__":
    unittest.main()
