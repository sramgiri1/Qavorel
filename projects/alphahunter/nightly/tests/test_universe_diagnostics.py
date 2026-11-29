import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.universe_diagnostics import build_universe_diagnostics


class UniverseDiagnosticsTests(unittest.TestCase):
    def test_universe_diagnostics_detects_duplicates_blanks_and_does_not_modify_seed(self):
        with tempfile.TemporaryDirectory() as tempdir:
            seed = Path(tempdir) / "universe.csv"
            original = "ticker,name_optional\nTEST,Test\nTEST,Duplicate\n,Bad\nbad ticker,Bad\n"
            seed.write_text(original, encoding="utf-8")
            config = load_calibration_config()
            config["input_files"]["universe_seed_csv"] = str(seed)
            diagnostics = build_universe_diagnostics(config, {"filtered_out": []}, {"failures": [{"ticker": "TEST"}]})
            reasons = [item.reason for item in diagnostics]
            self.assertIn("duplicate_ticker", reasons)
            self.assertIn("blank_ticker", reasons)
            self.assertIn("invalid_ticker_format", reasons)
            self.assertIn("data_fetch_failure", reasons)
            self.assertEqual(original, seed.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

