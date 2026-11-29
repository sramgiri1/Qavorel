import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.brain_v2 import apply_brain_v2
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.report import DISCLAIMER, contains_banned_language, write_reports
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate
from projects.alphahunter.nightly.types import ScannerResult


class BrainV2ReportTests(unittest.TestCase):
    def test_report_includes_brain_v2_sections_and_json_outputs(self):
        candidate = _candidate("TEST", 85)
        candidate["signals"]["upcoming_earnings_date"] = "2026-06-05"
        candidates, summary = apply_brain_v2([candidate], load_brain_config(), load_config(), {}, "2026-05-30T12:00:00Z")
        result = ScannerResult(
            generated_at="2026-05-30T12:00:00Z",
            config_used={},
            tickers_loaded=1,
            tickers_scanned=1,
            passed_filters=1,
            failed_filters=0,
            failures=[],
            filtered_out=[],
            all_scored_candidates=candidates,
            top_25=candidates[:1],
            output_paths={},
            disclaimer=DISCLAIMER,
            brain_v2_summary=summary,
        )
        with tempfile.TemporaryDirectory() as tempdir:
            paths = write_reports(result, Path(tempdir))
            markdown = paths["latest_report_markdown"].read_text(encoding="utf-8")
            self.assertTrue(paths["brain_v2_top_25"].exists())
            self.assertTrue(paths["brain_v2_summary"].exists())
        self.assertIn("Top 25 Brain v2 Candidates", markdown)
        self.assertIn("New Entrants", markdown)
        self.assertIn("Biggest Score Gainers", markdown)
        self.assertIn("Breakout Candidates", markdown)
        self.assertIn("Upcoming Earnings Watch", markdown)
        self.assertIn("High-Risk / Low-Confidence Watch", markdown)
        self.assertIn(DISCLAIMER, markdown)
        self.assertFalse(contains_banned_language(markdown))


if __name__ == "__main__":
    unittest.main()

