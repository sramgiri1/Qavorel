import unittest
from pathlib import Path

from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.universe_loader import load_universe


class UniverseLoaderTests(unittest.TestCase):
    def test_config_and_universe_csv_load(self):
        config = load_config()
        universe = load_universe(config["universe_file"], max_tickers=10)
        self.assertEqual("alphahunter_nightly_mvp", config["scanner_name"])
        self.assertEqual(10, len(universe))
        self.assertTrue(all(item.ticker for item in universe))

    def test_universe_limit_is_respected(self):
        config = load_config()
        universe = load_universe(config["universe_file"], max_tickers=3)
        self.assertEqual(["NVDA", "MSFT", "AAPL"], [item.ticker for item in universe])


if __name__ == "__main__":
    unittest.main()

