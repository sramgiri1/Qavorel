import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR

sys.path.insert(0, str(SIGNALS_DIR))

from signal_config import DEFAULT_SIGNAL_CONFIG_PATH, load_signal_config, load_signal_definitions


class SignalConfigTests(unittest.TestCase):
    def test_signal_config_loads_successfully(self):
        config = load_signal_config(DEFAULT_SIGNAL_CONFIG_PATH)
        self.assertEqual("alphahunter_core_signals_v1", config["signal_run_name"])
        self.assertEqual("mock", config["provider_name"])
        self.assertIn("price_lookbacks", config)

    def test_signal_definitions_load_successfully(self):
        definitions = load_signal_definitions()
        self.assertIn("revenue_growth_yoy", definitions)
        self.assertIn("negative_free_cash_flow_flag", definitions)
        self.assertGreaterEqual(len(definitions), 50)


if __name__ == "__main__":
    unittest.main()

