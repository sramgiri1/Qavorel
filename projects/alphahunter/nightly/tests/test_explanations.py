import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.brain_v2 import apply_brain_v2
from projects.alphahunter.nightly.brain.explanations import assert_no_banned_language
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class ExplanationTests(unittest.TestCase):
    def test_explanation_generator_creates_why_now_and_blocks_banned_language(self):
        ranked, _ = apply_brain_v2([_candidate("TEST", 80)], load_brain_config(), load_config(), {}, "2026-05-30T12:00:00Z")
        self.assertIn("Ranked by Brain v2", ranked[0]["brain_v2"]["explanation"]["why_now"])
        with self.assertRaises(ValueError):
            assert_no_banned_language("This is a buy.")


if __name__ == "__main__":
    unittest.main()

