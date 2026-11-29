import re
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]


class NoSecretsCommittedTests(unittest.TestCase):
    def test_provider_config_example_contains_no_obvious_secrets(self):
        text = (PROVIDERS_DIR / "provider_config.example.json").read_text(encoding="utf-8")
        forbidden_patterns = [
            r"sk-[A-Za-z0-9]",
            r"api[_-]?key['\"]?\s*[:=]\s*['\"][A-Za-z0-9]{16,}",
            r"secret['\"]?\s*[:=]\s*['\"][A-Za-z0-9]{8,}",
            r"token['\"]?\s*[:=]\s*['\"][A-Za-z0-9]{16,}",
        ]
        for pattern in forbidden_patterns:
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, text, re.IGNORECASE))

    def test_no_real_provider_config_file_exists(self):
        self.assertFalse((PROVIDERS_DIR / "provider_config.json").exists())


if __name__ == "__main__":
    unittest.main()
