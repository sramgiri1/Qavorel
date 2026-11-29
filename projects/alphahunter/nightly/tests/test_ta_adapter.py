import unittest

import pandas as pd

from projects.alphahunter.nightly.technical_indicators.ta_adapter import compute_ta_indicators, ta_package_status


class TAAdapterTests(unittest.TestCase):
    def test_computes_selected_indicators_when_ta_available(self):
        available, _, _ = ta_package_status()
        if not available:
            self.skipTest("ta is optional")
        df = _df(160)
        result = compute_ta_indicators(df, {"indicators": {}}, "ABC")
        names = {item["indicator_name"] for item in result["records"]}
        self.assertTrue(result["ta_available"])
        self.assertIn("rsi", names)
        self.assertIn("macd", names)
        self.assertIn("adx", names)
        self.assertIn("obv", names)

    def test_ta_missing_status_is_graceful(self):
        available, version, error = ta_package_status()
        self.assertTrue(available or error)
        if available:
            self.assertIsNotNone(version)


def _df(days: int) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Date": pd.date_range("2025-01-01", periods=days),
            "Open": [100 + idx * 0.5 for idx in range(days)],
            "High": [101 + idx * 0.5 for idx in range(days)],
            "Low": [99 + idx * 0.5 for idx in range(days)],
            "Close": [100 + idx * 0.5 for idx in range(days)],
            "Volume": [100000 + idx for idx in range(days)],
        }
    )


if __name__ == "__main__":
    unittest.main()

