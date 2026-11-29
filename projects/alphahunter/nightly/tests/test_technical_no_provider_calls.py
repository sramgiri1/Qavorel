import unittest

from projects.alphahunter.nightly.technical_indicators.technical_config import load_technical_config


class TechnicalNoProviderCallsTests(unittest.TestCase):
    def test_config_forbids_provider_calls(self):
        config = load_technical_config()
        self.assertFalse(config["provider_calls_allowed"])
        self.assertEqual("shadow", config["mode"])
        self.assertFalse(config["integration"]["feed_brain_v2"])
        self.assertFalse(config["integration"]["feed_alerts"])


if __name__ == "__main__":
    unittest.main()

