import unittest

from projects.alphahunter.nightly.universe.universe_cleanup import build_cleanup_suggestions
from projects.alphahunter.nightly.universe.universe_config import load_universe_config


class UniverseCleanupM9Tests(unittest.TestCase):
    def test_cleanup_suggestions_are_created(self):
        suggestions = build_cleanup_suggestions(load_universe_config(), [{"ticker": "BAD", "reason_code": "provider_error", "reason": "failed", "severity": "hard"}], [], [])
        self.assertEqual("BAD", suggestions[0]["ticker"])
        self.assertEqual("provider_error", suggestions[0]["reason_code"])


if __name__ == "__main__":
    unittest.main()
