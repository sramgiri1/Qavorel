import sys
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from provider_registry import ProviderRegistry, build_default_registry
from provider_types import ProviderCapability


class ProviderRegistryTests(unittest.TestCase):
    def test_register_and_retrieve_provider(self):
        registry = ProviderRegistry()
        provider = MockProvider()
        registry.register_provider("mock", provider)
        self.assertIs(provider, registry.get_provider("mock"))

    def test_list_providers_and_capabilities(self):
        registry = build_default_registry()
        self.assertIn("mock", registry.list_providers())
        capabilities = registry.list_capabilities("mock")
        self.assertIn(ProviderCapability.COMPANY_PROFILE, capabilities)
        self.assertIn(ProviderCapability.PRICE_HISTORY, capabilities)

    def test_find_providers_for_capability(self):
        registry = build_default_registry()
        providers = registry.find_providers_for_capability(ProviderCapability.NEWS)
        self.assertIn("mock", providers)

    def test_default_provider_is_mock(self):
        registry = build_default_registry()
        self.assertEqual("mock", registry.default_provider_name)
        self.assertEqual("mock", registry.get_default_provider().provider_name)


if __name__ == "__main__":
    unittest.main()
