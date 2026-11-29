import unittest

from projects.alphahunter.nightly.universe.universe_types import UniverseCandidate, UniverseExclusion


class UniverseTypesM9Tests(unittest.TestCase):
    def test_universe_types_serialize(self):
        candidate = UniverseCandidate(ticker="test", normalized_ticker="TEST")
        exclusion = UniverseExclusion(ticker="BAD", reason_code="invalid_symbol_format", reason="bad", severity="hard", source="test")
        self.assertEqual("TEST", candidate.to_dict()["normalized_ticker"])
        self.assertEqual("hard", exclusion.to_dict()["severity"])


if __name__ == "__main__":
    unittest.main()
