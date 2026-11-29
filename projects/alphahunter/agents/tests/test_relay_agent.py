import unittest

from agent_registry import build_default_agent_registry
from support import GENERATED_AT, fixture, config


class RelayAgentTests(unittest.TestCase):
    def test_relay_digest_includes_review_queue_summary(self):
        candidate_slate = fixture("mock_candidate_slate.json")
        report = fixture("mock_oracle_report.json")
        review_queue = [{"ticker": "TEST", "status": "required"}]
        digest = build_default_agent_registry().get_agent("RELAY").run(candidate_slate, [report], review_queue, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        self.assertEqual("daily", digest["daily"]["digest_type"])
        self.assertEqual(1, digest["daily"]["review_queue_summary"]["required"])
        self.assertTrue(digest["daily"]["backtest_caveats"])


if __name__ == "__main__":
    unittest.main()

