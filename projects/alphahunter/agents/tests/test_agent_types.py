import unittest

from support import GENERATED_AT
from agent_types import AgentClaim, AgentCitation, CandidateRecord, HumanReviewRecord


class AgentTypesTests(unittest.TestCase):
    def test_agent_types_can_serialize_to_json_dicts(self):
        claim = AgentClaim("claim_1", "Revenue growth was cited.", "growth", ["ev_1"], ["package.json"], 0.9, {"quality_status": "valid"})
        citation = AgentCitation("citation_1", "evidence", "package.json", evidence_id="ev_1", score_id="score_1")
        candidate = CandidateRecord(
            ticker="TEST",
            company_id="company_TEST",
            company_name="Test Systems Inc.",
            alpha_score=82.4,
            confidence=0.84,
            evidence_package_id="evidence_TEST",
            evidence_package_path="package.json",
            main_positive_signals=["Revenue growth was cited."],
            main_negative_signals=["Risk was cited."],
            risk_penalty=-3,
            missing_data_summary=[],
            backtest_context={"validation_status": "valid"},
            selection_reason="Meets deterministic filters.",
            human_review_required=True,
        )
        review = HumanReviewRecord("review_TEST", "TEST", GENERATED_AT, "required", ["Oracle report generated"], "report.json", "audit.json")
        self.assertEqual("claim_1", claim.to_dict()["claim_id"])
        self.assertEqual("ev_1", citation.to_dict()["evidence_id"])
        self.assertTrue(candidate.to_dict()["human_review_required"])
        self.assertEqual("required", review.to_dict()["status"])


if __name__ == "__main__":
    unittest.main()

