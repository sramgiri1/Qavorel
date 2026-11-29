import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from drawdown_analysis import drawdown_trough_date, max_drawdown


class DrawdownAnalysisTests(unittest.TestCase):
    def test_drawdown_analysis_identifies_max_drawdown(self):
        curve = [{"date": "2023-01-31", "value": 100}, {"date": "2023-02-28", "value": 80}, {"date": "2023-03-31", "value": 90}]
        self.assertAlmostEqual(-0.2, max_drawdown(curve))
        self.assertEqual("2023-02-28", drawdown_trough_date(curve))


if __name__ == "__main__":
    unittest.main()
