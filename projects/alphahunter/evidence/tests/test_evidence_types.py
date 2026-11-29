import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_types import EvidenceItem, build_data_quality, build_source_reference


class EvidenceTypesTests(unittest.TestCase):
    def test_evidence_item_maps_to_phase1_schema_shape(self):
        source = build_source_reference("test_source", GENERATED_AT)
        item = EvidenceItem(
            evidence_id="evidence_TEST_growth_revenue_growth_yoy",
            claim="Revenue growth YoY was 32.0%, contributing to the Growth Score.",
            evidence_type="derived_signal",
            evidence_category="positive",
            source_reference=source,
            confidence=0.9,
            relevance=0.8,
        )
        payload = item.to_schema()
        self.assertEqual({"evidence_id", "claim", "evidence_type", "source_reference", "confidence", "relevance"}, set(payload))

    def test_data_quality_builder_uses_required_fields(self):
        quality = build_data_quality(generated_at=GENERATED_AT, missing_fields=["revenue_growth_yoy"])
        self.assertEqual("valid", quality["quality_status"])
        self.assertIn("last_validated_at", quality)
        self.assertEqual(["revenue_growth_yoy"], quality["missing_fields"])


if __name__ == "__main__":
    unittest.main()
