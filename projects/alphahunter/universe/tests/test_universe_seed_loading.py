import sys
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_config import DEFAULT_CONFIG_PATH, load_seed_symbols, load_universe_config, resolve_path


class UniverseSeedLoadingTests(unittest.TestCase):
    def test_universe_seed_loads_successfully(self):
        config = load_universe_config(DEFAULT_CONFIG_PATH)
        symbols = load_seed_symbols(resolve_path(config.seed_file))
        self.assertIn("TEST", symbols)
        self.assertIn("MOCKETF", symbols)
        self.assertIn("UNKNOWN", symbols)
        self.assertEqual(len(symbols), len(set(symbols)))


if __name__ == "__main__":
    unittest.main()
