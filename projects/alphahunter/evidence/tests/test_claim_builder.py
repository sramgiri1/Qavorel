import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from claim_builder import ClaimBuilder
from evidence_exceptions import EvidenceClaimError


class ClaimBuilderTests(unittest.TestCase):
    def test_claim_builder_uses_deterministic_templates(self):
        claim = ClaimBuilder().build("growth", signal_label="revenue growth yoy", value=0.324)
        self.assertEqual("revenue growth yoy was 32.4%, contributing to the Growth Score.", claim)

    def test_claim_builder_formats_numeric_values(self):
        builder = ClaimBuilder()
        self.assertEqual("32.4%", builder.format_value(0.324))
        self.assertEqual("12.35", builder.format_value(12.345))

    def test_claim_builder_rejects_banned_recommendation_language(self):
        builder = ClaimBuilder(templates={"bad": "This is a guaranteed outcome."}, banned_terms=["guaranteed"])
        with self.assertRaises(EvidenceClaimError):
            builder.build("bad")


if __name__ == "__main__":
    unittest.main()
