import json
import io
import unittest
import urllib.error
from unittest.mock import patch

from projects.alphahunter.nightly.providers.fmp_client import FMPClient


class FMPClientMockedTests(unittest.TestCase):
    def test_build_url_redacts_api_key(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        url = client.build_fmp_url("quote", {"symbol": "TEST"}, redacted=True)
        self.assertIn("https://financialmodelingprep.com/stable/quote?", url)
        self.assertIn("symbol=TEST", url)
        self.assertIn("REDACTED", url)
        self.assertNotIn("secret_key", url)

    def test_base_url_defaults_to_stable(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        self.assertEqual("https://financialmodelingprep.com/stable", client.base_url)

    def test_profile_endpoint_uses_symbol_query(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        url = client.build_fmp_url("profile", {"symbol": "AAPL"}, redacted=True)
        self.assertIn("/stable/profile?", url)
        self.assertIn("symbol=AAPL", url)
        self.assertNotIn("/profile/AAPL", url)

    def test_historical_endpoint_uses_stable_path(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        url = client.build_fmp_url("historical_price_eod_full", {"symbol": "AAPL"}, redacted=True)
        self.assertIn("/stable/historical-price-eod/full?", url)
        self.assertIn("symbol=AAPL", url)

    def test_earnings_calendar_date_endpoint_uses_stable_path(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        url = client.build_fmp_url("earnings_calendar", {"from": "2026-06-04", "to": "2026-06-04"}, redacted=True)
        self.assertIn("/stable/earnings-calendar?", url)
        self.assertIn("from=2026-06-04", url)
        self.assertIn("to=2026-06-04", url)

    def test_stock_news_endpoint_uses_stable_path(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        url = client.build_fmp_url("stock_news", {"symbols": "AAPL", "limit": "10"}, redacted=True)
        self.assertIn("/stable/news/stock?", url)
        self.assertIn("symbols=AAPL", url)

    def test_get_stock_news_calls_stable_endpoint(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([{"symbol": "AAPL", "title": "Apple news"}])) as urlopen:
            response = client.get_stock_news("AAPL", limit=5)
        self.assertTrue(response.success)
        self.assertEqual("stock_news", response.endpoint_name)
        self.assertIn("symbols=AAPL", urlopen.call_args.args[0])

    def test_request_json_success(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([{"price": 10}])):
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertTrue(response.success)
        self.assertEqual(10, response.data[0]["price"])

    def test_unauthorized_response_is_sanitized(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        error = urllib.error.HTTPError("https://example.test?apikey=secret_key", 401, "unauthorized secret_key", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertFalse(response.success)
        self.assertEqual("unauthorized", response.error_type)
        self.assertNotIn("secret_key", response.error_message_sanitized)

    def test_rate_limit_response(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        error = urllib.error.HTTPError("https://example.test", 429, "rate", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertEqual("rate_limited", response.error_type)

    def test_invalid_json_response(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeRawResponse("not json")):
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertFalse(response.success)
        self.assertEqual("invalid_json", response.error_type)

    def test_timeout_response(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertFalse(response.success)
        self.assertEqual("timeout", response.error_type)

    def test_timeout_is_passed_to_urlopen(self):
        client = FMPClient({"provider_runtime": {"request_timeout_seconds": 7}, "retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([{"price": 10}])) as urlopen:
            client.request_json("quote", {"symbol": "TEST"})
        self.assertEqual(7, urlopen.call_args.kwargs["timeout"])

    def test_retry_count_is_capped_by_runtime_config(self):
        client = FMPClient({"provider_runtime": {"max_retries": 1, "retry_delay_seconds": 0}}, api_key="secret_key")
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")) as urlopen:
            response = client.request_json("quote", {"symbol": "TEST"})
        self.assertFalse(response.success)
        self.assertEqual(2, urlopen.call_count)

    def test_fmp_budget_stops_additional_calls(self):
        client = FMPClient({"fmp_budget": {"enabled": True, "max_live_calls_per_run": 1, "max_live_calls_per_ticker": 1}, "retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([{"price": 10}])) as urlopen:
            first = client.request_json("quote", {"symbol": "TEST"}, ticker="TEST")
            second = client.request_json("profile", {"symbol": "TEST"}, ticker="TEST")
        self.assertTrue(first.success)
        self.assertFalse(second.success)
        self.assertEqual("budget_exhausted", second.error_type)
        self.assertEqual(1, urlopen.call_count)

    def test_circuit_breaker_opens_after_failures(self):
        client = FMPClient({"provider_runtime": {"max_retries": 0, "circuit_breaker_failure_count": 1}, "retry": {"enabled": True}}, api_key="secret_key")
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")) as urlopen:
            first = client.request_json("quote", {"symbol": "TEST"}, ticker="TEST")
            second = client.request_json("profile", {"symbol": "TEST"}, ticker="TEST")
        self.assertEqual("timeout", first.error_type)
        self.assertEqual("circuit_open", second.error_type)
        self.assertEqual(1, urlopen.call_count)

    def test_legacy_path_is_blocked_before_live_call(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen") as urlopen:
            response = client.request_json("/profile/AAPL", ticker="AAPL")
        self.assertFalse(response.success)
        self.assertEqual("legacy_endpoint", response.error_type)
        urlopen.assert_not_called()

    def test_legacy_http_403_maps_to_legacy_endpoint(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        body = b'{"Error Message":"Legacy Endpoint: no longer supported"}'
        error = urllib.error.HTTPError("https://example.test", 403, "Forbidden", {}, io.BytesIO(body))
        with patch("urllib.request.urlopen", side_effect=error):
            response = client.request_json("profile", {"symbol": "AAPL"}, ticker="AAPL")
        self.assertFalse(response.success)
        self.assertEqual("legacy_endpoint", response.error_type)
        self.assertTrue(response.stable_migration_required)

    def test_profile_list_shape_normalizes_aliases(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([{"company_name": "Apple Inc.", "market_cap": 1}])):
            response = client.request_json("profile", {"symbol": "AAPL"}, ticker="AAPL")
        self.assertTrue(response.success)
        self.assertEqual("Apple Inc.", response.data[0]["companyName"])
        self.assertEqual(1, response.data[0]["mktCap"])

    def test_profile_dict_shape_normalizes_aliases(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse({"name": "Apple Inc.", "marketCap": 2})):
            response = client.request_json("profile", {"symbol": "AAPL"}, ticker="AAPL")
        self.assertTrue(response.success)
        self.assertEqual("Apple Inc.", response.data["companyName"])

    def test_empty_profile_response_does_not_crash(self):
        client = FMPClient({"retry": {"enabled": False}}, api_key="secret_key")
        with patch("urllib.request.urlopen", return_value=FakeResponse([])):
            response = client.request_json("profile", {"symbol": "AAPL"}, ticker="AAPL")
        self.assertFalse(response.success)
        self.assertEqual("empty_response", response.error_type)


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FakeRawResponse(FakeResponse):
    def read(self):
        return self.payload.encode("utf-8")


if __name__ == "__main__":
    unittest.main()
