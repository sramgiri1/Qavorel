import unittest

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.sector_diagnostics import build_sector_diagnostics
from projects.alphahunter.nightly.tests.test_candidate_diagnostics import _candidate


class SectorDiagnosticsTests(unittest.TestCase):
    def test_sector_diagnostics_detects_concentration(self):
        candidates = [_candidate(f"T{i}", 80) for i in range(10)]
        diagnostics = build_sector_diagnostics(candidates, load_calibration_config())
        self.assertIn("sector_concentration_above_threshold", diagnostics["warnings"])


if __name__ == "__main__":
    unittest.main()

