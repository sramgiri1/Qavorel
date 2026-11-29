import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from missing_data_analyzer import analyze_missing_data


class MissingDataAnalyzerTests(unittest.TestCase):
    def test_analyzer_identifies_critical_missing_fields(self):
        input_bundle = bundle("MOCKA")
        input_bundle.score_record["missing_data_notes"].append("missing revenue_growth_yoy")
        summary = analyze_missing_data(input_bundle)
        self.assertIn("revenue_growth_yoy", summary.missing_critical_inputs)
        self.assertTrue(summary.structured_signal_errors)


if __name__ == "__main__":
    unittest.main()
