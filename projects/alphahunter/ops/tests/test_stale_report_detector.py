import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.stale_report_detector import detect_stale_reports

from ops_test_helpers import make_old, make_ops_config


class StaleReportDetectorTests(unittest.TestCase):
    def test_stale_report_detector_detects_missing_files(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            Path(config["required_outputs"]["nightly"][0]).unlink()
            result = detect_stale_reports(config)
        self.assertEqual("failed", result.status)
        self.assertTrue(result.missing_required_outputs)

    def test_stale_report_detector_detects_old_files(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            make_old(config["required_outputs"]["nightly"][0], 72)
            result = detect_stale_reports(config)
        self.assertEqual("failed", result.status)
        self.assertTrue(result.stale_required_outputs)


if __name__ == "__main__":
    unittest.main()
