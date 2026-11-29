import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.technical_indicators.technical_report import write_technical_outputs


class TechnicalReportTests(unittest.TestCase):
    def test_writes_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            config = {
                "output": {
                    "technical_indicators_json": str(root / "indicators.json"),
                    "technical_signals_json": str(root / "signals.json"),
                    "technical_summary_json": str(root / "summary.json"),
                    "technical_report_md": str(root / "report.md"),
                }
            }
            payload = {
                "generated_at": "2026-01-01T00:00:00Z",
                "mode": "shadow",
                "indicators": [],
                "signals": [],
                "composites": [{"ticker": "ABC", "technical_confirmation_label": "Mixed Technical Setup"}],
                "summary": {"mode": "shadow", "provider_calls_made": 0},
            }
            paths = write_technical_outputs(payload, config)
            self.assertTrue(Path(paths["technical_summary_json"]).exists())
            self.assertTrue(Path(paths["technical_report_md"]).exists())
            self.assertIn("No Provider Calls", Path(paths["technical_report_md"]).read_text())


if __name__ == "__main__":
    unittest.main()
