import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.outcomes.outcome_report import OUTCOME_DISCLAIMER, build_outcome_summary, contains_banned_language, render_outcome_markdown, write_outcome_outputs
from projects.alphahunter.nightly.tests.outcome_test_helpers import write_outcome_fixture
from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config


class OutcomeReportTests(unittest.TestCase):
    def test_outcome_report_json_and_markdown_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = load_outcome_config(write_outcome_fixture(Path(tempdir)))
            records = [{
                "selection": {"ticker": "TEST"},
                "outcome": {"ticker": "TEST", "current_return": 0.1, "max_gain_since_selection": 0.2, "max_drawdown_since_selection": -0.05, "outcome_windows": {}, "status": "active"},
            }]
            summary = build_outcome_summary(records, [], "2026-05-30T12:00:00Z", "tracker")
            payload = {"generated_at": "2026-05-30T12:00:00Z", "new_selections": [], "candidate_outcomes": records, "summary": summary, "cohort_summary": {}, "signal_attribution": {}, "risk_outcome_summary": {}, "tailwind_outcome_summary": {}}
            paths = write_outcome_outputs(payload, config)
            self.assertTrue(Path(paths["latest_outcome_report_json"]).exists())
            self.assertTrue(Path(paths["latest_outcome_report_md"]).exists())

    def test_outcome_report_language_checker_allows_disclaimer_only(self):
        self.assertFalse(contains_banned_language(OUTCOME_DISCLAIMER))
        self.assertTrue(contains_banned_language("This will outperform."))


if __name__ == "__main__":
    unittest.main()
