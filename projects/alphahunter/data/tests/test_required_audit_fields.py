import json
import sys
import unittest
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = DATA_DIR / "schemas"
EXAMPLES_DIR = DATA_DIR / "examples"
VALIDATORS_DIR = DATA_DIR / "validators"
sys.path.insert(0, str(VALIDATORS_DIR))

from validate_schema import AUDIT_FIELDS, AUDITED_SCHEMA_FILES


class RequiredAuditFieldTests(unittest.TestCase):
    def test_audited_schema_files_require_common_audit_fields(self):
        for schema_name in AUDITED_SCHEMA_FILES:
            with self.subTest(schema=schema_name):
                schema = json.loads((SCHEMAS_DIR / schema_name).read_text(encoding="utf-8"))
                properties = schema["properties"]
                required = set(schema["required"])
                for field in AUDIT_FIELDS:
                    self.assertIn(field, properties)
                    self.assertIn(field, required)

    def test_audited_examples_include_common_audit_fields(self):
        for schema_name in AUDITED_SCHEMA_FILES:
            example_name = schema_name.replace(".schema.json", ".example.json")
            with self.subTest(example=example_name):
                example = json.loads((EXAMPLES_DIR / example_name).read_text(encoding="utf-8"))
                for field in AUDIT_FIELDS:
                    self.assertIn(field, example)

    def test_score_is_reproducible_from_stored_inputs(self):
        score = json.loads((EXAMPLES_DIR / "score.example.json").read_text(encoding="utf-8"))
        self.assertGreater(len(score["formulas_used"]), 0)
        self.assertGreater(len(score["raw_signal_values"]), 0)
        self.assertGreater(len(score["component_scores"]), 0)
        for component in score["component_scores"]:
            self.assertIn("formula", component)
            self.assertIn("input_signals", component)

    def test_research_report_has_review_status_and_disclaimer(self):
        report = json.loads((EXAMPLES_DIR / "research_report.example.json").read_text(encoding="utf-8"))
        self.assertIn("human_review_status", report)
        self.assertIn("disclaimer", report)
        self.assertIn(report["human_review_status"], {
            "not_required",
            "required",
            "approved",
            "rejected",
            "needs_revision",
        })
        self.assertTrue(report["disclaimer"])


if __name__ == "__main__":
    unittest.main()
