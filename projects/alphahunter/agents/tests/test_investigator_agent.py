import unittest

from agent_registry import build_default_agent_registry
from research_context import ResearchContextBuilder
from support import GENERATED_AT, config


class InvestigatorAgentTests(unittest.TestCase):
    def test_investigator_memo_includes_risk_evidence_and_missing_data(self):
        registry = build_default_agent_registry()
        ticker_context = ResearchContextBuilder(config()).build_ticker_context("TEST")
        analyst = registry.get_agent("ANALYST").run(ticker_context, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        memo = registry.get_agent("INVESTIGATOR").run(ticker_context, analyst, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        self.assertTrue(memo["risk_evidence_summary"])
        self.assertTrue(memo["missing_data_warnings"])
        self.assertIn("weighed against", memo["bear_case_summary"])


if __name__ == "__main__":
    unittest.main()

