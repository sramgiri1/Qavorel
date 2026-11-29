import unittest

from projects.alphahunter.nightly.backtest.backtest_config import backtest_enabled, load_backtest_config


class LightweightBacktestConfigTests(unittest.TestCase):
    def test_lightweight_backtest_config_loads(self):
        config = load_backtest_config()
        self.assertEqual("alphahunter_m11_lightweight_backtest", config["backtest_name"])
        self.assertTrue(backtest_enabled({"use_lightweight_backtest": True}, config))
        self.assertFalse(backtest_enabled({"use_lightweight_backtest": False}, config))


if __name__ == "__main__":
    unittest.main()
