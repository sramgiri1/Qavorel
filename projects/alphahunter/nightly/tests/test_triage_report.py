import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.triage_test_helpers import write_triage_fixture
from projects.alphahunter.nightly.triage.triage_config import load_triage_config
from projects.alphahunter.nightly.triage.triage_report import TRIAGE_DISCLAIMER, build_summary, contains_banned_language, write_triage_outputs


class TriageReportTests(unittest.TestCase):
    def test_triage_report_json_and_markdown_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = load_triage_config(write_triage_fixture(Path(tempdir)))
            payload = {
                "generated_at": "2026-05-31T00:00:00Z",
                "summary": build_summary("2026-05-31T00:00:00Z", "triage", [], {"new_entrants": []}, [], [], []),
                "buckets": {"new_entrants": []},
                "review_queue": [],
                "watchlist_memory": [],
                "dropped_candidates": [],
            }
            paths = write_triage_outputs(payload, config)
            self.assertTrue(Path(paths["latest_triage_report_json"]).exists())
            self.assertTrue(Path(paths["latest_triage_report_md"]).exists())

    def test_triage_report_language_checker_allows_disclaimer_only(self):
        self.assertFalse(contains_banned_language(TRIAGE_DISCLAIMER))
        self.assertTrue(contains_banned_language("This is risk-free."))


if __name__ == "__main__":
    unittest.main()
