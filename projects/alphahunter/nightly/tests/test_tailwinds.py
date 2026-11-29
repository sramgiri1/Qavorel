import unittest

from projects.alphahunter.nightly.tailwinds import match_tailwind


class TailwindTests(unittest.TestCase):
    def test_tailwind_matching_works(self):
        result = match_tailwind({
            "sector": "Technology",
            "industry": "Semiconductor Equipment",
            "description": "The company sells wafer process control tools for semiconductor manufacturing.",
        })
        self.assertIn(result["category"], {"semiconductor_equipment", "semiconductors"})
        self.assertGreaterEqual(result["score"], 6)

    def test_unknown_tailwind_is_supported(self):
        result = match_tailwind({"sector": "Consumer Defensive", "industry": "Grocery", "description": "Stores."})
        self.assertEqual("none_or_unknown", result["category"])


if __name__ == "__main__":
    unittest.main()

