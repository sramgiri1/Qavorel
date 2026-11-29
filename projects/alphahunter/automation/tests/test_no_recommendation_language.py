import unittest

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.automation.digest.digest_safety import run_digest_safety_checks
from projects.alphahunter.automation.digest.html_renderer import DIGEST_DISCLAIMER
from projects.alphahunter.automation.email_templates import contains_banned_language, render_failure_email, render_success_email


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_recommendation_language_in_rendered_email_outputs(self):
        report = {
            "generated_at": "2026-05-30T12:00:00Z",
            "tickers_scanned": 1,
            "passed_filters": 1,
            "failed_filters": 0,
            "top_25": [{
                "ticker": "TEST",
                "company_name": "Test Systems Inc.",
                "score": 80.0,
                "confidence": 0.9,
                "reasons": ["Scanner score ranked this research candidate."],
                "risk_flags": ["missing_fundamentals"],
                "missing_data": ["fundamentals"],
            }],
        }
        success = render_success_email(report, "# Report", load_config(), {"latest_report_markdown": "report.md"})
        failure = render_failure_email("2026-05-30T12:00:00Z", "scanner", "mock error", "log.json", True)
        self.assertFalse(contains_banned_language(success))
        self.assertFalse(contains_banned_language(failure))

    def test_digest_safety_blocks_recommendation_language_outside_disclaimer(self):
        result = run_digest_safety_checks(f"<p>{DIGEST_DISCLAIMER}</p><p>trade now</p>", DIGEST_DISCLAIMER, "Subject")
        self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()
