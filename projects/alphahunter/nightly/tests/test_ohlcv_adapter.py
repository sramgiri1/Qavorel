import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.technical_indicators.ohlcv_adapter import build_ohlcv_bundle, discover_local_price_history


class OHLCVAdapterTests(unittest.TestCase):
    def test_normalizes_columns_and_uses_adjusted_close(self):
        rows = _history(130)
        config = {"price_history": {"minimum_days_required": 120, "use_adjusted_close": True, "fallback_to_close": True, "require_volume": True}}
        bundle, df = build_ohlcv_bundle("ABC", {"ticker": "ABC", "price_history": rows}, config)
        self.assertTrue(bundle.dataframe_ready)
        self.assertTrue(bundle.adjusted_close_used)
        self.assertEqual(["Date", "Open", "High", "Low", "Close", "Volume"], list(df.columns))
        self.assertAlmostEqual(rows[0]["adjusted_close"], float(df.iloc[0]["Close"]))

    def test_rejects_insufficient_history(self):
        config = {"price_history": {"minimum_days_required": 120}}
        bundle, df = build_ohlcv_bundle("ABC", {"ticker": "ABC", "price_history": _history(20)}, config)
        self.assertIsNone(df)
        self.assertFalse(bundle.dataframe_ready)
        self.assertIn("insufficient", bundle.errors[0])

    def test_discovers_provider_cache_without_provider_calls(self):
        with tempfile.TemporaryDirectory() as tempdir:
            cache = Path(tempdir) / "provider_cache"
            cache.mkdir()
            (cache / "yfinance_ABC_all_1y.json").write_text(json.dumps({"data": {"price_history": _history(130)}}), encoding="utf-8")
            config = {"input_files": {"provider_cache_dir": str(cache)}}
            history, source = discover_local_price_history("ABC", {"ticker": "ABC"}, config)
        self.assertEqual("provider_cache", source)
        self.assertEqual(130, len(history))


def _history(days: int):
    return [
        {"date": f"2026-01-{(idx % 28) + 1:02d}", "open": 10 + idx, "high": 11 + idx, "low": 9 + idx, "close": 10 + idx, "adjusted_close": 10.5 + idx, "volume": 1000 + idx}
        for idx in range(days)
    ]


if __name__ == "__main__":
    unittest.main()

