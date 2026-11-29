import unittest

from projects.alphahunter.nightly.triage.dropped_tracker import detect_dropped_candidates


class DroppedTrackerTests(unittest.TestCase):
    def test_dropped_tracker_detects_dropped_candidates(self):
        memory = [{"ticker": "OLD", "company_name": "Old", "latest_rank": 2, "latest_status": "active"}]
        dropped = detect_dropped_candidates(memory, [{"ticker": "TEST"}], {"OLD": {"current_return": -0.1}})
        self.assertEqual("OLD", dropped[0]["ticker"])
        self.assertEqual("outcome_weakened", dropped[0]["reason_inferred"])


if __name__ == "__main__":
    unittest.main()
