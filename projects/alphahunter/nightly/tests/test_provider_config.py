import unittest

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.providers.provider_registry import load_provider_config


class ProviderConfigTests(unittest.TestCase):
    def test_provider_config_loads(self):
        provider_config = load_provider_config()
        nightly_config = load_config()
        self.assertEqual("cache-first", provider_config["provider_mode"])
        self.assertEqual("etrade", provider_config["primary_provider"])
        self.assertTrue(provider_config["etrade_market_data"]["use_as_primary_quote_provider"])
        self.assertEqual("https://financialmodelingprep.com/stable", provider_config["fmp"]["base_url"])
        self.assertTrue(provider_config["fmp"]["use_stable_endpoints"])
        self.assertFalse(provider_config["fmp"]["legacy_endpoints_enabled"])
        self.assertIn("provider_config_file", nightly_config)


if __name__ == "__main__":
    unittest.main()
