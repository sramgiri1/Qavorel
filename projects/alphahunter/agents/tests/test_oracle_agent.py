import unittest

from agent_registry import build_default_agent_registry
from report_safety import REQUIRED_ORACLE_DISCLAIMER
from research_context import ResearchContextBuilder
from support import GENERATED_AT, config


class OracleAgentTests(unittest.TestCase):
    def test_oracle_report_requires_prior_memos_and_includes_balanced_sections(self):
        registry = build_default_agent_registry()
        ticker_context = ResearchContextBuilder(config()).build_ticker_context("TEST")
        run_context = {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()}
        analyst = registry.get_agent("ANALYST").run(ticker_context, run_context)
        investigator = registry.get_agent("INVESTIGATOR").run(ticker_context, analyst, run_context)
        auditor = registry.get_agent("AUDITOR").run(ticker_context, analyst, investigator, run_context)
        report = registry.get_agent("ORACLE").run(ticker_context, analyst, investigator, auditor, run_context)
        self.assertTrue(report["positive_case"])
        self.assertTrue(report["negative_case"])
        self.assertTrue(report["backtest_context"])
        self.assertEqual("required", report["human_review_status"])
        self.assertEqual(REQUIRED_ORACLE_DISCLAIMER, report["disclaimer"])
        self.assertTrue(report["safety_check"]["passed"])


if __name__ == "__main__":
    unittest.main()

