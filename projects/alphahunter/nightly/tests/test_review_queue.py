import unittest

from projects.alphahunter.nightly.triage.review_queue import build_review_queue


class ReviewQueueTests(unittest.TestCase):
    def test_review_queue_creates_review_items(self):
        buckets = {"new_entrants": [{"ticker": "TEST", "company_name": "Test", "priority_score": 92, "reason": "new", "risk_flags": [], "missing_data": [], "outcome_context": {}}]}
        queue = build_review_queue(buckets)
        self.assertEqual("TEST", queue[0]["ticker"])
        self.assertEqual("open", queue[0]["status"])


if __name__ == "__main__":
    unittest.main()
