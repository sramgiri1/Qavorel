import json
import sys
import unittest
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = DATA_DIR / "examples"
SCHEMAS_DIR = DATA_DIR / "schemas"
VALIDATORS_DIR = DATA_DIR / "validators"
sys.path.insert(0, str(VALIDATORS_DIR))

from validate_schema import validate_instance


def walk_source_references(value: Any):
    if isinstance(value, dict):
        if "source_reference" in value:
            yield value["source_reference"]
        if "source_references" in value and isinstance(value["source_references"], list):
            yield from value["source_references"]
        for child in value.values():
            yield from walk_source_references(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_source_references(child)


class SourceReferenceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.source_schema = json.loads(
            (SCHEMAS_DIR / "source_reference.schema.json").read_text(encoding="utf-8")
        )

    def test_all_embedded_source_references_are_valid(self):
        for example_path in sorted(EXAMPLES_DIR.glob("*.example.json")):
            example = json.loads(example_path.read_text(encoding="utf-8"))
            refs = list(walk_source_references(example))
            if example_path.name not in {"data_quality.example.json", "source_reference.example.json"}:
                self.assertGreater(len(refs), 0, example_path.name)
            for index, ref in enumerate(refs):
                with self.subTest(example=example_path.name, source_reference=index):
                    validate_instance(ref, self.source_schema, current_schema=self.source_schema)

    def test_evidence_package_claims_have_source_references(self):
        evidence = json.loads(
            (EXAMPLES_DIR / "evidence_package.example.json").read_text(encoding="utf-8")
        )
        for section_name in ["positive_evidence", "negative_evidence", "neutral_evidence"]:
            for item in evidence[section_name]:
                with self.subTest(section=section_name, evidence_id=item["evidence_id"]):
                    self.assertTrue(item["claim"])
                    self.assertIn("source_reference", item)
                    validate_instance(
                        item["source_reference"],
                        self.source_schema,
                        current_schema=self.source_schema,
                    )

    def test_research_report_claims_trace_to_evidence(self):
        report = json.loads(
            (EXAMPLES_DIR / "research_report.example.json").read_text(encoding="utf-8")
        )
        sections = ["summary", "bull_case", "bear_case", "key_signals", "key_risks"]
        for section in sections:
            claims = report[section] if isinstance(report[section], list) else [report[section]]
            for claim in claims:
                with self.subTest(section=section):
                    self.assertGreater(len(claim["evidence_ids"]), 0)
                    self.assertGreater(len(claim["source_references"]), 0)


if __name__ == "__main__":
    unittest.main()
