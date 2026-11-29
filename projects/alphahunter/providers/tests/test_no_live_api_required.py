import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from provider_registry import build_default_registry
from provider_types import ProviderStatus


class NoLiveApiRequiredTests(unittest.TestCase):
    def test_default_registry_builds_without_api_keys(self):
        registry = build_default_registry()
        self.assertEqual("mock", registry.get_default_provider().provider_name)

    def test_mock_provider_makes_no_socket_connections(self):
        registry = build_default_registry()
        provider = registry.get_default_provider()
        with patch.object(socket, "create_connection") as create_connection:
            provider.get_company_profile("TEST")
            provider.get_price_history("TEST", "2026-05-28", "2026-05-29")
            provider.get_news("TEST", "2026-05-01", "2026-05-30")
            create_connection.assert_not_called()

    def test_future_provider_stubs_return_not_implemented(self):
        registry = build_default_registry()
        for provider_name in registry.list_providers():
            if provider_name == "mock":
                continue
            provider = registry.get_provider(provider_name)
            with self.subTest(provider=provider_name):
                result = provider.get_company_profile("TEST")
                self.assertFalse(result.success)
                self.assertEqual(ProviderStatus.NOT_IMPLEMENTED, result.status)
                self.assertGreater(len(result.errors), 0)


if __name__ == "__main__":
    unittest.main()
