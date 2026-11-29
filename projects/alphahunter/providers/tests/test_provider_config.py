import json
import sys
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from provider_registry import ProviderRegistry


CONFIG_PATH = PROVIDERS_DIR / "provider_config.example.json"


class ProviderConfigTests(unittest.TestCase):
    def test_provider_config_example_is_valid_json(self):
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        self.assertEqual("mock", config["default_provider"])
        self.assertIn("providers", config)
        self.assertIn("mock", config["providers"])

    def test_registry_can_load_config_without_credentials(self):
        registry = ProviderRegistry()
        registry.load_from_config(CONFIG_PATH)
        self.assertEqual("mock", registry.default_provider_name)

    def test_config_uses_environment_variable_names_only(self):
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        for name, provider_config in config["providers"].items():
            with self.subTest(provider=name):
                for key, value in provider_config.items():
                    if key.endswith("_env"):
                        self.assertIsInstance(value, str)
                        self.assertTrue(value.endswith("_KEY") or value.endswith("_AGENT") or value.endswith("_DIR"))
                    self.assertNotIn("sk-", str(value))
                    self.assertNotIn("secret", str(value).lower())


if __name__ == "__main__":
    unittest.main()
