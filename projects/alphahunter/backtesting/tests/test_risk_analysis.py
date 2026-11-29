import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from risk_analysis import concentration_by_position


class RiskAnalysisTests(unittest.TestCase):
    def test_risk_analysis_identifies_concentration(self):
        concentration = concentration_by_position({"TEST": {"value": 90}, "MOCKA": {"value": 10}})
        self.assertEqual(0.9, concentration["TEST"])


if __name__ == "__main__":
    unittest.main()
