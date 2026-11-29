import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.providers.provider_report import write_provider_report


class ProviderReportTests(unittest.TestCase):
    def test_provider_report_writes_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output_dir = root / "out"
            summary = {
                "provider_mode": "fallback",
                "providers_enabled": ["fmp", "yfinance"],
                "providers_available": ["fmp", "yfinance"],
                "primary_provider": "fmp",
                "tickers_requested": 1,
                "tickers_successful": 1,
                "tickers_failed": 0,
                "field_source_counts": {"fmp": 4, "yfinance": 1},
                "fallback_counts": {},
                "cache_hit_count": 0,
                "cache_miss_count": 1,
                "low_quality_count": 0,
            }
            paths = write_provider_report(output_dir, summary, [{"provider": "fmp", "field": "market_cap"}], [], [], fmp_key_status="present")
            self.assertTrue(paths["latest_provider_validation"].exists())
            self.assertTrue(paths["latest_provider_validation_markdown"].exists())
            payload = json.loads(paths["latest_provider_validation"].read_text(encoding="utf-8"))
            self.assertIn(payload["validation_status"], {"passed", "passed_with_warnings"})
            self.assertEqual("stable", payload["fmp_endpoint_family"])
            markdown = paths["latest_provider_validation_markdown"].read_text(encoding="utf-8")
            self.assertIn("FMP endpoint family: stable", markdown)


if __name__ == "__main__":
    unittest.main()
