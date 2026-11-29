import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.provider_health import check_provider_health

from ops_test_helpers import make_ops_config


class ProviderHealthTests(unittest.TestCase):
    def test_provider_health_reads_validation(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            result = check_provider_health(config)
        self.assertEqual("healthy", result.status)

    def test_provider_health_detects_high_ticker_failure_rate(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            path = Path(config["paths"]["provider_logs_dir"]) / "latest_provider_summary.json"
            path.write_text(json.dumps({"providers_available": ["fmp"], "tickers_requested": 10, "tickers_failed": 5}), encoding="utf-8")
            result = check_provider_health(config)
        self.assertEqual("failed", result.status)


if __name__ == "__main__":
    unittest.main()
