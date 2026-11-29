import unittest

from agent_registry import build_default_agent_registry
from research_context import ResearchContextBuilder
from support import GENERATED_AT, config


class AnalystAgentTests(unittest.TestCase):
    def test_analyst_memo_uses_positive_evidence_and_includes_risks(self):
        ticker_context = ResearchContextBuilder(config()).build_ticker_context("TEST")
        memo = build_default_agent_registry().get_agent("ANALYST").run(ticker_context, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        self.assertTrue(memo["positive_evidence_summary"])
        self.assertTrue(memo["risks_acknowledged"])
        self.assertTrue(memo["citations"])
        self.assertEqual("required", memo["human_review_status"])


if __name__ == "__main__":
    unittest.main()

