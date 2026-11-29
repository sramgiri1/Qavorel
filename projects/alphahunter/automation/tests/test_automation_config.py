import unittest

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.automation.emailer import Emailer


class AutomationConfigTests(unittest.TestCase):
    def test_automation_config_loads(self):
        config = load_config()
        self.assertEqual("qavorel_market_brief_automation", config["automation_name"])
        self.assertEqual("America/New_York", config["timezone"])
        self.assertIn("scanner_command", config)

    def test_missing_email_env_vars_are_handled_cleanly(self):
        config = load_config()
        config["email"]["dry_run"] = False
        result = Emailer(config).send_email("Subject", "Body", dry_run=False)
        self.assertFalse(result["success"])
        self.assertIn("missing SMTP environment variables", result["error_message"])
        self.assertTrue(result["missing_environment"])


if __name__ == "__main__":
    unittest.main()
