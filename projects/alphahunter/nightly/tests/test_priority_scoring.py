import unittest

from projects.alphahunter.nightly.tests.triage_test_helpers import triage_candidate
from projects.alphahunter.nightly.triage.priority_scoring import priority_score
from projects.alphahunter.nightly.triage.triage_config import load_triage_config


class PriorityScoringTests(unittest.TestCase):
    def test_priority_scoring_clamps_and_scores(self):
        score = priority_score(triage_candidate(brain_v2_score=120), "new_entrants", load_triage_config())
        self.assertLessEqual(score, 100)
        self.assertGreater(score, 0)


if __name__ == "__main__":
    unittest.main()
