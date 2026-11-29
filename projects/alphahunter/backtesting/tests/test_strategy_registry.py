import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy_registry import build_default_strategy_registry


class StrategyRegistryTests(unittest.TestCase):
    def test_strategy_registry_registers_and_lists_strategies(self):
        registry = build_default_strategy_registry()
        self.assertIn("top_alpha_score", registry.list_strategies())
        self.assertIsNotNone(registry.get_strategy("component_leader"))


if __name__ == "__main__":
    unittest.main()
