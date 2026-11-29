import unittest

from projects.alphahunter.automation.digest.digest_types import DigestAlert, DigestCandidate, DigestStatus


class DigestTypesTests(unittest.TestCase):
    def test_digest_types_serialize(self):
        status = DigestStatus(generated_at="2026-05-30T12:00:00Z", scanner_status="ok")
        candidate = DigestCandidate(ticker="TEST", brain_v2_score=80.0)
        alert = DigestAlert(ticker="TEST", alert_type="score_surge")
        self.assertEqual("ok", status.to_dict()["scanner_status"])
        self.assertEqual(80.0, candidate.to_dict()["brain_v2_score"])
        self.assertEqual("score_surge", alert.to_dict()["alert_type"])


if __name__ == "__main__":
    unittest.main()
