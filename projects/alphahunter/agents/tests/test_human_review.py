import tempfile
import unittest
from pathlib import Path

from human_review import create_review_record, determine_human_review, write_review_item
from support import GENERATED_AT, default_evidence_package, default_score, human_review_rules


class HumanReviewTests(unittest.TestCase):
    def test_human_review_is_required_for_oracle_reports(self):
        context = {"score": default_score(), "evidence_package": default_evidence_package(), "risk_penalty": -3}
        status, reasons = determine_human_review(context, {"status": "passed"}, human_review_rules())
        self.assertEqual("required", status)
        self.assertIn("Oracle report generated", reasons)

    def test_human_review_item_is_created(self):
        with tempfile.TemporaryDirectory() as tempdir:
            record = create_review_record("TEST", GENERATED_AT, ["Oracle report generated"], "report.json", "audit.json")
            path = write_review_item(record, Path(tempdir))
            self.assertTrue(path.exists())
            self.assertEqual("required", record["status"])


if __name__ == "__main__":
    unittest.main()

