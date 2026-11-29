import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.data_fetcher import DataFetchError
from projects.alphahunter.nightly.scanner import NightlyScanner
from projects.alphahunter.nightly.types import StockData


class ScannerSmokeTests(unittest.TestCase):
    def test_scanner_handles_missing_fundamentals_and_ticker_fetch_error(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            universe = temp / "universe.csv"
            universe.write_text("ticker,name_optional\nTEST,Test Systems Inc.\nFAIL,Failure Inc.\n", encoding="utf-8")
            config = load_config()
            config["universe_file"] = str(universe)
            config["output_dir"] = str(temp / "output")
            config["max_tickers_per_run"] = 2
            result = NightlyScanner(config, data_fetcher=MockFetcher()).run()
            output_dir = temp / "output"
            self.assertEqual(1, result.passed_filters)
            self.assertEqual(1, len(result.failures))
            self.assertTrue((output_dir / "latest_report.md").exists())
            self.assertTrue((output_dir / "latest_report.json").exists())
            self.assertTrue((output_dir / "top_25.json").exists())
            self.assertTrue((output_dir / "run_log.json").exists())
            self.assertIn("missing_fundamentals", result.top_25[0]["risk_flags"])


class MockFetcher:
    def fetch(self, ticker: str, period: str = "1y") -> StockData:
        if ticker == "FAIL":
            raise DataFetchError("mock failure")
        return StockData(
            ticker=ticker,
            company_name="Test Systems Inc.",
            info={
                "market_cap": 2000000000,
                "sector": "Technology",
                "industry": "Data Infrastructure",
                "description": "Builds cloud infrastructure and machine learning infrastructure software.",
            },
            price_history=_history(),
            fetched_at="2026-05-30T20:00:00Z",
            warnings=[],
        )


def _history():
    rows = []
    for day in range(252):
        price = 10 + day * 0.05
        volume = 500000 + day * 3000
        rows.append({
            "date": f"2025-01-{(day % 28) + 1:02d}",
            "open": price - 0.1,
            "high": price + 0.2,
            "low": price - 0.2,
            "close": price,
            "adjusted_close": price,
            "volume": volume,
        })
    return rows


if __name__ == "__main__":
    unittest.main()

