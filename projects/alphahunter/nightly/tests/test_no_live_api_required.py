import unittest
from unittest.mock import patch

from projects.alphahunter.nightly.providers.fmp_provider import FMPProvider
from projects.alphahunter.nightly.providers.finnhub_provider import FinnhubProvider


class NoLiveApiRequiredTests(unittest.TestCase):
    def test_mocked_provider_tests_do_not_require_live_http(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("live HTTP attempted")):
            fmp = FMPProvider({"enabled": True, "api_key_env": "MISSING"}, {})
            finnhub = FinnhubProvider({"enabled": True, "api_key_env": "MISSING"}, {})
            self.assertFalse(fmp.is_available)
            self.assertFalse(finnhub.is_available)


if __name__ == "__main__":
    unittest.main()

