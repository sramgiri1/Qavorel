import unittest

from report_safety import REQUIRED_ORACLE_DISCLAIMER, banned_language_hits, check_report_safety


class ReportSafetyTests(unittest.TestCase):
    def test_report_safety_allows_required_disclaimer(self):
        report = {
            "key_risks": ["Risk evidence is present."],
            "missing_data": [],
            "backtest_context": {"caveat": "Backtest context is hypothetical."},
            "human_review_status": "required",
            "disclaimer": REQUIRED_ORACLE_DISCLAIMER,
        }
        result = check_report_safety(report)
        self.assertTrue(result["passed"])
        self.assertEqual([], banned_language_hits(REQUIRED_ORACLE_DISCLAIMER))

    def test_report_safety_detects_banned_language_and_missing_sections(self):
        result = check_report_safety("Buy this guaranteed winner.", require_disclaimer=False)
        self.assertFalse(result["passed"])
        self.assertIn("buy", result["hits"])


if __name__ == "__main__":
    unittest.main()

