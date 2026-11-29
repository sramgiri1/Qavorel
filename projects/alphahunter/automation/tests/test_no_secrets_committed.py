import unittest
from pathlib import Path

from projects.alphahunter.automation.automation_config import AUTOMATION_DIR


class NoSecretsCommittedTests(unittest.TestCase):
    def test_no_secrets_are_committed_in_config_files(self):
        text = "\n".join(path.read_text(encoding="utf-8") for path in (AUTOMATION_DIR / "config").glob("*"))
        forbidden = ["sk-", "AIza", "password123", "smtp_password_value", "ALPHAHUNTER_SMTP_PASSWORD="]
        for token in forbidden:
            self.assertNotIn(token, text)

    def test_no_trading_functionality_exists(self):
        text = "\n".join(path.read_text(encoding="utf-8") for path in AUTOMATION_DIR.glob("*.py"))
        self.assertNotIn("place_order", text)
        self.assertNotIn("execute_trade", text)
        self.assertNotIn("broker", text.lower())


if __name__ == "__main__":
    unittest.main()

