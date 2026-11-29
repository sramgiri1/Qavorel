import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, context

sys.path.insert(0, str(SIGNALS_DIR))

from signal_registry import build_default_signal_registry


class SignalRegistryTests(unittest.TestCase):
    def test_signal_registry_registers_and_lists_signals(self):
        registry = build_default_signal_registry()
        signals = registry.list_signals()
        self.assertIn("revenue_growth_yoy", signals)
        self.assertIn("gross_margin", registry.list_signals_by_category("quality"))

    def test_signal_registry_runs_signal(self):
        registry = build_default_signal_registry()
        result = registry.run_signal("revenue_growth_yoy", bundle(), context()).to_dict()
        self.assertEqual("revenue_growth_yoy", result["signal_name"])
        self.assertFalse(result["error_state"]["has_error"])


if __name__ == "__main__":
    unittest.main()

