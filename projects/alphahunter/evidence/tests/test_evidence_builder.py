import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, make_temp_config

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_builder import build_evidence_packages


class EvidenceBuilderTests(unittest.TestCase):
    def test_evidence_builder_reads_phase_outputs_and_creates_packages(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        self.assertEqual(2, result.total_tickers)
        self.assertEqual(2, result.packages_created)
        self.assertEqual([], result.errors)

    def test_evidence_builder_separates_evidence_sections(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_config(tempdir)
            result = build_evidence_packages(config_path=config_path, output_dir=Path(tempdir) / "evidence", generated_at=GENERATED_AT)
        package = next(package for package in result.evidence_packages if package["ticker"] == "TEST")
        self.assertTrue(package["positive_evidence"])
        self.assertTrue(package["neutral_evidence"])
        self.assertIn("missing_data", package)


if __name__ == "__main__":
    unittest.main()
