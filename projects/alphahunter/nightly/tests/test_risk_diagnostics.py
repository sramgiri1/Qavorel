import unittest

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.risk_diagnostics import build_risk_diagnostics
from projects.alphahunter.nightly.tests.test_candidate_diagnostics import _candidate


class RiskDiagnosticsTests(unittest.TestCase):
    def test_risk_diagnostics_summarizes_top_25_risk(self):
        candidate = _candidate("RISK", 80)
        candidate["confidence"] = 0.4
        candidate["risk_flags"] = ["missing_fundamentals", "low_liquidity", "price_below_200dma"]
        candidate["signals"]["provider_conflicts"] = ["price conflict"]
        diagnostics = build_risk_diagnostics([candidate], load_calibration_config())
        metrics = {item["metric"]: item["count"] for item in diagnostics["metrics"]}
        self.assertEqual(1, metrics["low_confidence_count"])
        self.assertEqual(1, metrics["missing_fundamentals_count"])
        self.assertEqual(1, metrics["provider_conflict_count"])


if __name__ == "__main__":
    unittest.main()

