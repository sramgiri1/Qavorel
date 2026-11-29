import unittest

from projects.alphahunter.nightly.technical_indicators.technical_config import load_technical_config, technical_indicators_enabled


class TechnicalConfigTests(unittest.TestCase):
    def test_config_loads_shadow_mode(self):
        config = load_technical_config()
        self.assertEqual("shadow", config["mode"])
        self.assertFalse(config["provider_calls_allowed"])
        self.assertEqual("ta", config["required_package"])

    def test_enabled_respects_nightly_flag(self):
        config = load_technical_config()
        self.assertTrue(technical_indicators_enabled({"use_technical_indicators": True}, config))
        self.assertFalse(technical_indicators_enabled({"use_technical_indicators": False}, config))


if __name__ == "__main__":
    unittest.main()

