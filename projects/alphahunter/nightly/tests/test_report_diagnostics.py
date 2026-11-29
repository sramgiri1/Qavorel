import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.report_diagnostics import build_report_diagnostics
from projects.alphahunter.nightly.report import DISCLAIMER


class ReportDiagnosticsTests(unittest.TestCase):
    def test_report_diagnostics_checks_sections_and_detects_missing_disclaimer_and_banned_language(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            latest_json = temp / "latest_report.json"
            latest_md = temp / "latest_report.md"
            top_json = temp / "top_25.json"
            brain_json = temp / "brain_v2_top_25.json"
            candidate = {"ticker": "TEST", "brain_v2": {}, "reasons": ["reason"], "risk_flags": [], "missing_data": []}
            latest_json.write_text(json.dumps({"provider_summary": {"provider_mode": "fallback"}}), encoding="utf-8")
            top_json.write_text(json.dumps([candidate]), encoding="utf-8")
            brain_json.write_text(json.dumps([candidate]), encoding="utf-8")
            latest_md.write_text("\n".join([
                "Top 25 Brain v2 Candidates",
                "New Entrants",
                "Biggest Score Gainers",
                "Breakout Candidates",
                "Volume Surge Candidates",
                "High-Risk / Low-Confidence Watch",
                "Provider / Data Quality",
                DISCLAIMER,
            ]), encoding="utf-8")
            config = load_calibration_config()
            config["input_files"]["latest_report_json"] = str(latest_json)
            config["input_files"]["top_25_json"] = str(top_json)
            config["input_files"]["brain_v2_top_25_json"] = str(brain_json)
            diagnostics = build_report_diagnostics(config)
            self.assertTrue(all(item.passed for item in diagnostics))
            latest_md.write_text("Top 25 Brain v2 Candidates\nThis is a moonshot.", encoding="utf-8")
            diagnostics = build_report_diagnostics(config)
            results = {item.check_name: item.passed for item in diagnostics}
            self.assertFalse(results["disclaimer exists"])
            self.assertFalse(results["no recommendation language appears"])


if __name__ == "__main__":
    unittest.main()

