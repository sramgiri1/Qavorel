import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.report import DISCLAIMER, contains_banned_language, write_reports
from projects.alphahunter.nightly.types import ScannerResult


class ReportTests(unittest.TestCase):
    def test_report_generation_creates_markdown_and_json(self):
        candidate = _candidate()
        result = ScannerResult(
            generated_at="2026-05-30T20:00:00Z",
            config_used={"scanner_name": "test"},
            tickers_loaded=1,
            tickers_scanned=1,
            passed_filters=1,
            failed_filters=0,
            failures=[],
            filtered_out=[],
            all_scored_candidates=[candidate],
            top_25=[candidate],
            output_paths={},
            disclaimer=DISCLAIMER,
        )
        with tempfile.TemporaryDirectory() as tempdir:
            paths = write_reports(result, Path(tempdir))
            markdown = paths["latest_report_markdown"].read_text(encoding="utf-8")
        self.assertIn("Top 25 Research Candidates", markdown)
        self.assertIn(DISCLAIMER, markdown)

    def test_report_generation_blocks_banned_language_outside_disclaimer(self):
        self.assertFalse(contains_banned_language(DISCLAIMER))
        self.assertTrue(contains_banned_language("This is a buy idea."))


def _candidate():
    return {
        "ticker": "TEST",
        "company_name": "Test Systems Inc.",
        "score": 72.0,
        "confidence": 0.8,
        "passed_filters": True,
        "filter_failures": [],
        "signals": {
            "latest_price": 12.5,
            "market_cap": 1500000000,
            "price_return_3m": 0.15,
            "price_return_6m": 0.22,
            "relative_volume_30d": 1.3,
            "distance_from_52_week_high": -0.04,
            "price_above_50dma": True,
            "price_above_200dma": True,
        },
        "score_breakdown": {"final_score": 72},
        "risk_flags": [],
        "missing_data": [],
        "tailwind": {"category": "ai_infrastructure", "strength": "strong"},
        "reasons": ["Scanner score came from available signals."],
    }


if __name__ == "__main__":
    unittest.main()

