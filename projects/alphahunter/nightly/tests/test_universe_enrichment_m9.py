import unittest

from projects.alphahunter.nightly.universe.universe_config import load_universe_config
from projects.alphahunter.nightly.universe.universe_enrichment import enrich_candidates
from projects.alphahunter.nightly.tests.universe_m9_test_helpers import mock_enrichment


class UniverseEnrichmentM9Tests(unittest.TestCase):
    def test_enrichment_uses_mock_data_and_handles_failure_records(self):
        config = load_universe_config()
        candidates = [{"ticker": "TEST", "normalized_ticker": "TEST"}, {"ticker": "FAIL", "normalized_ticker": "FAIL"}]
        enriched, failures = enrich_candidates(config, candidates, mock_data={**mock_enrichment(), "FAIL": {"errors": ["mock failure"]}})
        self.assertEqual(2, len(enriched))
        self.assertEqual("Technology", enriched[0]["sector"])
        self.assertIn("mock failure", enriched[1]["errors"])


if __name__ == "__main__":
    unittest.main()
