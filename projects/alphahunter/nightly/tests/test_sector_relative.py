import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.sector_relative import add_sector_relative_fields
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class SectorRelativeTests(unittest.TestCase):
    def test_sector_relative_ranking_works_and_missing_sector_does_not_crash(self):
        candidates = [_candidate("A", 90), _candidate("B", 70), _candidate("C", 50), _candidate("D", 60)]
        candidates[-1]["signals"]["sector"] = None
        add_sector_relative_fields(candidates, load_brain_config())
        self.assertEqual(1, candidates[0]["brain_v2"]["sector_rank"])
        self.assertIn("sector_relative_score", candidates[-1]["brain_v2"])


if __name__ == "__main__":
    unittest.main()

