import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EVIDENCE_DIR, expected_package

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_validator import EvidenceValidator


class EvidenceValidatorTests(unittest.TestCase):
    def test_validator_accepts_fixture_package(self):
        result = EvidenceValidator().validate(expected_package())
        self.assertTrue(result.passed)
        self.assertEqual([], result.errors)

    def test_validator_detects_banned_language(self):
        package = expected_package()
        package["positive_evidence"][0]["claim"] = "This is a guaranteed outcome."
        result = EvidenceValidator().validate(package)
        self.assertFalse(result.passed)
        self.assertIn("guaranteed", result.banned_language_hits)


if __name__ == "__main__":
    unittest.main()
