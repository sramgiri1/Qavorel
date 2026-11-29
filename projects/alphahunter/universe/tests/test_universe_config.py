import sys
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_config import DEFAULT_CONFIG_PATH, assign_market_cap_bucket, load_market_cap_buckets, load_universe_config


class UniverseConfigTests(unittest.TestCase):
    def test_universe_config_loads_successfully(self):
        config = load_universe_config(DEFAULT_CONFIG_PATH)
        self.assertEqual("alphahunter_default", config.universe_name)
        self.assertEqual("seed_file", config.input_mode)
        self.assertEqual("mock", config.provider_name)
        self.assertEqual(300000000, config.filters["min_market_cap"])
        self.assertEqual(50000000000, config.filters["max_market_cap"])

    def test_market_cap_buckets_are_assigned_correctly(self):
        buckets = load_market_cap_buckets()
        cases = [
            (None, "unknown"),
            (299999999, "out_of_range_below"),
            (300000000, "micro_cap"),
            (1000000000, "small_cap"),
            (5000000000, "mid_cap"),
            (20000000000, "large_emerging"),
            (50000000001, "out_of_range_above"),
        ]
        for market_cap, expected in cases:
            with self.subTest(market_cap=market_cap):
                self.assertEqual(expected, assign_market_cap_bucket(market_cap, buckets))


if __name__ == "__main__":
    unittest.main()
