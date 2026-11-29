import unittest
from unittest.mock import patch

from projects.alphahunter.nightly import run
from projects.alphahunter.nightly.providers.fmp_client import FMPClientResponse
from projects.alphahunter.nightly.providers.fmp_stable_probe import run_fmp_stable_probe


class FMPStableProbeTests(unittest.TestCase):
    def test_fmp_stable_probe_makes_one_mocked_call(self):
        response = FMPClientResponse(
            True,
            "/profile",
            data=[{"symbol": "AAPL", "companyName": "Apple Inc."}],
            status_code=200,
            endpoint_name="profile",
            endpoint_family="stable",
            url_path_sanitized="/profile",
        )
        with patch("projects.alphahunter.nightly.providers.fmp_stable_probe.FMPClient") as client_cls, patch(
            "projects.alphahunter.nightly.providers.fmp_stable_probe.write_fmp_stable_probe_outputs",
            return_value={},
        ), patch("projects.alphahunter.nightly.providers.fmp_stable_probe._update_latest_provider_validation"):
            client = client_cls.return_value
            client.base_url = "https://financialmodelingprep.com/stable"
            client.get_company_profile.return_value = response
            client.fmp_budget = {"requests_attempted": 1, "requests_succeeded": 1, "requests_failed": 0}
            client.runtime_events = []
            result = run_fmp_stable_probe(symbol="AAPL", max_fmp_calls=1)
        client.get_company_profile.assert_called_once_with("AAPL")
        self.assertTrue(result["fmp_live_request_succeeded"])
        self.assertEqual(1, result["fmp_requests_attempted"])

    def test_fmp_stable_probe_cli_does_not_run_scanner(self):
        result = {
            "fmp_live_request_succeeded": True,
            "fmp_endpoint_family": "stable",
            "fmp_requests_attempted": 1,
            "last_fmp_http_status": 200,
        }
        with patch.object(run, "run_fmp_stable_probe", return_value=result) as probe, patch.object(run, "NightlyScanner") as scanner:
            code = run.main(["--fmp-stable-probe", "--symbol", "AAPL", "--max-fmp-calls", "1"])
        self.assertEqual(0, code)
        probe.assert_called_once()
        scanner.assert_not_called()

    def test_full_scanner_falls_back_when_stable_probe_missing(self):
        class Args:
            provider_mode = "cache-first"
            allow_unstable_fmp = False

        args = Args()
        config = {"provider_mode": "cache-first"}
        with patch.object(run, "_fmp_stable_probe_passed", return_value=False):
            run._apply_fmp_stable_probe_guard(args, config)
        self.assertEqual("yfinance-only", args.provider_mode)
        self.assertEqual("yfinance-only", config["provider_mode"])


if __name__ == "__main__":
    unittest.main()
