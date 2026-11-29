import unittest

from projects.alphahunter.nightly.calibration.candidate_diagnostics import diagnose_candidate
from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config
from projects.alphahunter.nightly.calibration.quality_review import build_quality_review
from projects.alphahunter.nightly.tests.test_candidate_diagnostics import _candidate


class QualityReviewTests(unittest.TestCase):
    def test_quality_review_produces_grade(self):
        thresholds = load_calibration_config()["thresholds"]
        diagnostics = [diagnose_candidate(_candidate("A", 85), thresholds), diagnose_candidate(_candidate("B", 70), thresholds)]
        review = build_quality_review(diagnostics)
        self.assertEqual(2, review["total_top_25_count"])
        self.assertIn(review["quality_grade"], {"excellent", "good", "mixed", "weak", "poor"})


if __name__ == "__main__":
    unittest.main()

