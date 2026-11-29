import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly.technical_indicators.indicator_builder import build_technical_indicators


class IndicatorBuilderTests(unittest.TestCase):
    def test_builder_uses_local_cache_and_makes_no_provider_calls(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = _config(tempdir)
            result = build_technical_indicators(config)
        self.assertEqual(0, result["provider_calls_made"])
        self.assertTrue(result["local_only_mode"])
        self.assertEqual(1, result["summary"]["candidates_processed"])

    def test_ta_missing_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = _config(tempdir)
            with patch("projects.alphahunter.nightly.technical_indicators.indicator_builder.ta_package_status", return_value=(False, None, "install ta==0.11.0")):
                result = build_technical_indicators(config)
        self.assertFalse(result["ta_available"])
        self.assertEqual("Technical Indicators Unavailable", result["composites"][0]["technical_confirmation_label"])


def _config(tempdir: str) -> dict:
    root = Path(tempdir)
    cache = root / "provider_cache"
    cache.mkdir()
    top = root / "top_25.json"
    top.write_text(json.dumps([{"ticker": "ABC", "company_name": "ABC Inc."}]), encoding="utf-8")
    (cache / "yfinance_ABC_all_1y.json").write_text(json.dumps({"data": {"price_history": _history(160)}}), encoding="utf-8")
    return {
        "technical_system_name": "test",
        "enabled": True,
        "mode": "shadow",
        "input_files": {"top_25_json": str(top), "provider_cache_dir": str(cache)},
        "price_history": {"minimum_days_required": 120, "use_adjusted_close": True, "fallback_to_close": True, "require_volume": True},
        "indicators": {},
        "signal_mapping": {},
        "composite_weights": {"trend": 35, "momentum": 25, "volume_confirmation": 25, "volatility_risk": 15},
    }


def _history(days: int):
    return [
        {"date": f"2025-01-{(idx % 28) + 1:02d}", "open": 100 + idx, "high": 101 + idx, "low": 99 + idx, "close": 100 + idx, "adjusted_close": 100 + idx, "volume": 100000 + idx}
        for idx in range(days)
    ]


if __name__ == "__main__":
    unittest.main()

