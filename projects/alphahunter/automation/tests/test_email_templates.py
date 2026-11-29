import unittest

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.automation.email_templates import DISCLAIMER, contains_banned_language, render_failure_email, render_success_email


class EmailTemplateTests(unittest.TestCase):
    def test_success_email_renders_with_disclaimer_and_no_banned_language(self):
        report = _report_json()
        body = render_success_email(report, "# Report", load_config(), {"latest_report_markdown": "report.md"})
        self.assertIn("Top 1 research candidates", body)
        self.assertIn("Smart alerts summary", body)
        self.assertIn("Outcome tracking summary", body)
        self.assertIn("Watchlist triage summary", body)
        self.assertIn(DISCLAIMER, body)
        self.assertFalse(contains_banned_language(body))

    def test_failure_email_renders_with_disclaimer_and_no_banned_language(self):
        body = render_failure_email("2026-05-30T12:00:00Z", "scanner", "mock error", "log.json", True)
        self.assertIn("Failure stage: scanner", body)
        self.assertIn(DISCLAIMER, body)
        self.assertFalse(contains_banned_language(body))

    def test_banned_language_checker_allows_exact_disclaimer_only(self):
        self.assertFalse(contains_banned_language(DISCLAIMER))
        self.assertTrue(contains_banned_language("This will outperform."))


def _report_json():
    return {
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
        "outcome_summary": {
            "tracked_candidate_count": 1,
            "new_selections_today": 1,
            "completed_windows": {"one_day": 0, "one_week": 0},
            "best_current_candidate": {"ticker": "TEST", "return": 0.01},
            "weakest_current_candidate": {"ticker": "TEST", "return": 0.01},
        },
        "outcome_report_path": "outcomes/latest_outcome_report.md",
        "triage_summary": {
            "review_queue_count": 1,
            "new_entrant_count": 1,
            "rising_candidate_count": 0,
            "high_risk_count": 0,
            "dropped_count": 0,
            "top_review_items": [{"ticker": "TEST"}],
        },
        "triage_report_path": "triage/latest_triage_report.md",
        "alert_summary": {
            "critical_count": 0,
            "important_count": 1,
            "watch_count": 1,
            "suppressed_alerts": 0,
            "alert_counts_by_type": {
                "high_score_new_entrant": 1,
                "score_surge": 1,
                "breakout_confirmed": 0,
                "volume_surge": 0,
                "risk_worsened": 0,
                "data_quality_issue": 0,
            },
            "top_alerts": [{"ticker": "TEST", "alert_type": "high_score_new_entrant"}],
        },
        "alert_report_path": "alerts/latest_alerts.md",
    }


if __name__ == "__main__":
    unittest.main()
