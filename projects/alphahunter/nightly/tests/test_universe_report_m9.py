import unittest

from projects.alphahunter.nightly.universe.universe_report import UNIVERSE_DISCLAIMER, contains_banned_language, render_universe_report


class UniverseReportM9Tests(unittest.TestCase):
    def test_universe_report_renders_and_blocks_language(self):
        payload = {
            "summary": {
                "generated_at": "2026-05-31T00:00:00Z",
                "source_symbol_count": 1,
                "unique_symbol_count": 1,
                "enriched_symbol_count": 1,
                "eligible_count": 1,
                "excluded_count": 0,
            },
            "excluded": [],
            "cleanup_suggestions": [],
        }
        markdown = render_universe_report(payload)
        self.assertIn("Universe Build Summary", markdown)
        self.assertIn(UNIVERSE_DISCLAIMER, markdown)
        self.assertFalse(contains_banned_language(markdown))
        self.assertTrue(contains_banned_language("This is risk-free."))


if __name__ == "__main__":
    unittest.main()
