import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.scanner import NightlyScanner
from projects.alphahunter.nightly.providers.provider_types import ProviderField, TickerData


class ScannerWithProviderRouterTests(unittest.TestCase):
    def test_scanner_uses_provider_router_and_writes_provider_summary(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            universe = temp / "universe.csv"
            universe.write_text("ticker,name_optional\nTEST,Test Systems Inc.\n", encoding="utf-8")
            config = load_config()
            config["universe_file"] = str(universe)
            config["output_dir"] = str(temp / "out")
            config["max_tickers_per_run"] = 1
            with patch("projects.alphahunter.nightly.data_fetcher.ProviderRouter", FakeRouter):
                result = NightlyScanner(config).run()
            self.assertEqual(1, result.passed_filters)
            self.assertTrue((temp / "out" / "provider_logs" / "latest_provider_summary.json").exists())
            markdown = (temp / "out" / "latest_report.md").read_text(encoding="utf-8")
            self.assertIn("Provider / Data Quality", markdown)
            self.assertEqual("high", result.top_25[0]["signals"]["provider_quality_band"])


class FakeRouter:
    def __init__(self, *args, **kwargs):
        self._summary = {
            "generated_at": "2026-05-30T00:00:00Z",
            "provider_mode": "fallback",
            "providers_enabled": ["fmp", "finnhub", "yfinance"],
            "providers_available": ["yfinance"],
            "primary_provider": "fmp",
            "fallback_providers": ["finnhub", "yfinance"],
            "tickers_requested": 1,
            "tickers_successful": 1,
            "tickers_failed": 0,
            "field_source_counts": {"yfinance": 4},
            "fallback_counts": {"yfinance": 1},
            "cache_hit_count": 0,
            "cache_miss_count": 1,
            "low_quality_count": 0,
            "warnings": [],
            "errors": [],
        }

    def fetch_ticker(self, ticker, period):
        data = TickerData(
            ticker=ticker,
            company_name="Test Systems Inc.",
            sector="Technology",
            industry="Data Infrastructure",
            description="Cloud infrastructure",
            latest_price=20,
            market_cap=2000000000,
            price_history=[{"date": f"2025-01-{(idx % 28) + 1:02d}", "close": 10 + idx * 0.08, "adjusted_close": 10 + idx * 0.08, "volume": 1000000 + idx * 1000} for idx in range(130)],
            revenue_growth=0.2,
            profit_margin=0.1,
            primary_provider="yfinance",
            data_quality={"quality_score": 0.9, "quality_band": "high", "confidence_adjustment": -0.1, "provider_conflicts": []},
        )
        data.provider_sources = {"latest_price": ProviderField(20, "yfinance", "2026-05-30T00:00:00Z").to_dict()}
        return data

    def summary(self):
        class Summary:
            def __init__(self, payload):
                self.payload = payload
            def to_dict(self):
                return self.payload
        return Summary(self._summary)

    def write_provider_logs(self, output_dir):
        directory = Path(output_dir) / "provider_logs"
        directory.mkdir(parents=True, exist_ok=True)
        paths = {
            "latest_provider_summary": directory / "latest_provider_summary.json",
            "provider_failures": directory / "provider_failures.json",
            "provider_field_sources": directory / "provider_field_sources.json",
        }
        paths["latest_provider_summary"].write_text(json.dumps(self._summary), encoding="utf-8")
        paths["provider_failures"].write_text("[]", encoding="utf-8")
        paths["provider_field_sources"].write_text("[]", encoding="utf-8")
        return paths


if __name__ == "__main__":
    unittest.main()

