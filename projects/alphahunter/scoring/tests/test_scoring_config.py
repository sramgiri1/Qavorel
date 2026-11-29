import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR

sys.path.insert(0, str(SCORING_DIR))

from scoring_config import load_component_definitions, load_industry_tailwind_rules, load_scoring_config


class ScoringConfigTests(unittest.TestCase):
    def test_scoring_config_loads_successfully(self):
        config = load_scoring_config()
        self.assertEqual("alpha_score_v1", config["score_name"])
        self.assertEqual(20, config["component_max_scores"]["growth"])

    def test_component_definitions_load_successfully(self):
        definitions = load_component_definitions()
        self.assertIn("growth", definitions)
        self.assertIn("risk_penalty", definitions)

    def test_industry_tailwind_rules_load_successfully(self):
        rules = load_industry_tailwind_rules()
        self.assertIn("ai_infrastructure", rules["categories"])
        self.assertIn("scores", rules)


if __name__ == "__main__":
    unittest.main()

