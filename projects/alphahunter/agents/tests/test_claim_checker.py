import copy
import unittest

from claim_checker import check_claims
from support import default_evidence_package


class ClaimCheckerTests(unittest.TestCase):
    def test_claim_checker_validates_supported_claims(self):
        package = default_evidence_package()
        evidence_id = package["positive_evidence"][0]["evidence_id"]
        claims = [{"claim_id": "claim_supported", "claim_text": "Supported.", "evidence_ids": [evidence_id], "source_paths": ["package.json"]}]
        result = check_claims(claims, package)
        self.assertTrue(result["passed"])
        self.assertEqual(1, result["supported_claims"])

    def test_claim_checker_detects_unsupported_and_numeric_mismatch_claims(self):
        package = default_evidence_package()
        claims = [
            {"claim_id": "claim_missing", "claim_text": "Unsupported.", "evidence_ids": [], "source_paths": []},
            {"claim_id": "claim_bad_number", "claim_text": "Wrong number.", "evidence_ids": [package["positive_evidence"][0]["evidence_id"]], "source_paths": ["package.json"], "numeric_value": 1, "source_value": 2},
        ]
        result = check_claims(copy.deepcopy(claims), package)
        self.assertFalse(result["passed"])
        self.assertEqual(2, result["unsupported_claims"])


if __name__ == "__main__":
    unittest.main()

