import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import SCORING_DIR, bundle, context

sys.path.insert(0, str(SCORING_DIR))

from components.industry_tailwind_score import calculate


class IndustryTailwindScoreTests(unittest.TestCase):
    def test_industry_tailwind_score_matches_deterministic_keyword_rules(self):
        result = calculate(bundle(), context())
        self.assertEqual(7, result.raw_score)
        self.assertIn("deterministic keyword rules", result.explanation)

    def test_industry_tailwind_score_does_not_use_ai_or_live_news(self):
        input_bundle = bundle()
        with patch("socket.create_connection") as create_connection:
            result = calculate(input_bundle, context())
            create_connection.assert_not_called()
        self.assertGreater(result.raw_score, 0)


if __name__ == "__main__":
    unittest.main()

