import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.technical_indicators.technical_integration import run_technical_indicators


class TechnicalIntegrationTests(unittest.TestCase):
    def test_technical_only_integration_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = _write_config(tempdir)
            result = run_technical_indicators(config_path)
            self.assertEqual(0, result["summary"]["provider_calls_made"])
            self.assertTrue(Path(result["output_paths"]["technical_report_md"]).exists())


def _write_config(tempdir: str) -> Path:
    root = Path(tempdir)
    cache = root / "provider_cache"
    cache.mkdir()
    top = root / "top_25.json"
    top.write_text(json.dumps([{"ticker": "ABC", "company_name": "ABC Inc."}]), encoding="utf-8")
    (cache / "yfinance_ABC_all_1y.json").write_text(json.dumps({"data": {"price_history": _history(160)}}), encoding="utf-8")
    config = {
        "technical_system_name": "test",
        "enabled": True,
        "mode": "shadow",
        "input_files": {"top_25_json": str(top), "provider_cache_dir": str(cache)},
        "output": {
            "technical_indicators_json": str(root / "indicators.json"),
            "technical_signals_json": str(root / "signals.json"),
            "technical_summary_json": str(root / "summary.json"),
            "technical_report_md": str(root / "report.md"),
        },
        "price_history": {"minimum_days_required": 120, "use_adjusted_close": True, "fallback_to_close": True, "require_volume": True},
        "indicators": {},
        "signal_mapping": {},
        "composite_weights": {"trend": 35, "momentum": 25, "volume_confirmation": 25, "volatility_risk": 15},
    }
    path = root / "technical_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def _history(days: int):
    return [
        {"date": f"2025-01-{(idx % 28) + 1:02d}", "open": 100 + idx, "high": 101 + idx, "low": 99 + idx, "close": 100 + idx, "adjusted_close": 100 + idx, "volume": 100000 + idx}
        for idx in range(days)
    ]


if __name__ == "__main__":
    unittest.main()
