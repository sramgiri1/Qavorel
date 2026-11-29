import unittest

from projects.alphahunter.automation.digest.digest_config import load_digest_config


class EmailDigestConfigTests(unittest.TestCase):
    def test_email_digest_config_loads(self):
        config = load_digest_config()
        self.assertTrue(config["enabled"])
        self.assertEqual("qavorel_market_brief_digest", config["digest_name"])
        self.assertIn("latest_digest_html", config["output"])


if __name__ == "__main__":
    unittest.main()
