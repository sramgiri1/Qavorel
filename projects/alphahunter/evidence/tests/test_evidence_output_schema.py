import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EVIDENCE_DIR, expected_package

sys.path.insert(0, str(EVIDENCE_DIR))
sys.path.insert(0, str(EVIDENCE_DIR.parent / "providers"))

from normalization.schema_validator import validate_record


class EvidenceOutputSchemaTests(unittest.TestCase):
    def test_evidence_package_validates_against_phase1_schema(self):
        self.assertEqual([], validate_record(expected_package(), "evidence_package.schema.json"))

    def test_every_evidence_item_has_required_fields(self):
        package = expected_package()
        for section in ["positive_evidence", "negative_evidence", "neutral_evidence"]:
            for item in package[section]:
                self.assertIn("claim", item)
                self.assertIn("evidence_type", item)
                self.assertIn("confidence", item)
                self.assertIn("relevance", item)
                self.assertIn("source_reference", item)


if __name__ == "__main__":
    unittest.main()
