import unittest

from projects.alphahunter.nightly.providers.provider_registry import ProviderRegistry, load_provider_config


class ProviderRegistryTests(unittest.TestCase):
    def test_provider_registry_lists_providers_and_handles_missing_keys(self):
        config = load_provider_config()
        config["enabled_providers"]["fmp"]["api_key_env"] = "ALPHAHUNTER_TEST_MISSING_FMP_KEY"
        config["enabled_providers"]["finnhub"]["api_key_env"] = "ALPHAHUNTER_TEST_MISSING_FINNHUB_KEY"
        registry = ProviderRegistry(config)
        self.assertIn("yfinance", registry.list_providers())
        self.assertIn("fmp", registry.list_providers())
        self.assertIn("finnhub", registry.list_providers())
        self.assertIn("yfinance", registry.available_providers())
        self.assertNotIn("fmp", registry.available_providers())
        self.assertNotIn("finnhub", registry.available_providers())


if __name__ == "__main__":
    unittest.main()
