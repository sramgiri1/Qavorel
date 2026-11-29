import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context

sys.path.insert(0, str(SCORING_DIR))

from scoring_registry import build_default_scoring_registry


class ScoringRegistryTests(unittest.TestCase):
    def test_scoring_registry_registers_and_lists_components(self):
        registry = build_default_scoring_registry()
        self.assertIn("growth", registry.list_components())
        self.assertIn("risk_penalty", registry.list_components())

    def test_scoring_registry_runs_all_components(self):
        components = build_default_scoring_registry().run_all_components(bundle(), context())
        self.assertEqual(8, len(components))


if __name__ == "__main__":
    unittest.main()

