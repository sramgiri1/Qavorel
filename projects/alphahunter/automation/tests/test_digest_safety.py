import unittest

from projects.alphahunter.automation.digest.digest_safety import run_digest_safety_checks
from projects.alphahunter.automation.digest.html_renderer import DIGEST_DISCLAIMER


class DigestSafetyTests(unittest.TestCase):
    def test_safety_catches_banned_language(self):
        result = run_digest_safety_checks(f"<p>{DIGEST_DISCLAIMER}</p><p>buy now</p>", DIGEST_DISCLAIMER, "Subject")
        self.assertFalse(result.passed)

    def test_safety_allows_exact_disclaimer_phrase(self):
        result = run_digest_safety_checks(f"<p>{DIGEST_DISCLAIMER}</p>", DIGEST_DISCLAIMER, "Subject")
        self.assertTrue(result.passed)

    def test_safety_allows_uppercase_signal_labels(self):
        body = f"<p>{DIGEST_DISCLAIMER}</p><p>STRONG_BUY BUY SELL_REVIEW SELL HOLD WATCH AVOID NEEDS_REVIEW DATA_BLOCKED</p>"
        result = run_digest_safety_checks(body, DIGEST_DISCLAIMER, "Subject")
        self.assertTrue(result.passed)

    def test_safety_detects_fake_secret_values(self):
        result = run_digest_safety_checks(f"<p>{DIGEST_DISCLAIMER}</p><p>fake-secret-value</p>", DIGEST_DISCLAIMER, "Subject", fake_secret_values=["fake-secret-value"])
        self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()
