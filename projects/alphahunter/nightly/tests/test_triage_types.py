import unittest

from projects.alphahunter.nightly.triage.triage_types import ReviewQueueItem, TriageCandidate


class TriageTypesTests(unittest.TestCase):
    def test_triage_types_serialize(self):
        candidate = TriageCandidate("TEST", "Test", 1, None, 80, None, None, 75, 0.8, 0.9, "reasonable", "Tech", "Software", "datacenter", {}, [], [], [], [], {}, 1, 1, "2026-05-30", "2026-05-31", None, None, "high")
        self.assertEqual("TEST", candidate.to_dict()["ticker"])
        queue = ReviewQueueItem("TEST_2026-05-31", "TEST", "Test", "reason", "low", ["new_entrants"], 90, [], [], {}, "2026-05-31T00:00:00Z")
        self.assertEqual("open", queue.to_dict()["status"])


if __name__ == "__main__":
    unittest.main()
