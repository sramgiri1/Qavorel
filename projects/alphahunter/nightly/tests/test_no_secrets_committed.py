import unittest
import re
from pathlib import Path


class NoSecretsCommittedTests(unittest.TestCase):
    def test_no_provider_secrets_are_committed(self):
        suffixes = {".py", ".json", ".csv", ".md", ".txt"}
        self_path = Path(__file__).resolve()
        text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in Path("projects/alphahunter/nightly").rglob("*")
            if path.is_file() and path.suffix in suffixes and path.resolve() != self_path
        )
        self.assertIsNone(re.search(r"\bsk-[A-Za-z0-9_-]{16,}", text))
        for token in ["AIza", "password123", "real_api_key", "live_secret", "smtp_password_value"]:
            self.assertNotIn(token, text)


if __name__ == "__main__":
    unittest.main()
