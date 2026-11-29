import unittest

from agent_registry import build_default_agent_registry
from research_context import ResearchContextBuilder
from support import GENERATED_AT, config


class AuditorAgentTests(unittest.TestCase):
    def test_auditor_validates_claim_coverage(self):
        registry = build_default_agent_registry()
        ticker_context = ResearchContextBuilder(config()).build_ticker_context("TEST")
        run_context = {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()}
        analyst = registry.get_agent("ANALYST").run(ticker_context, run_context)
        investigator = registry.get_agent("INVESTIGATOR").run(ticker_context, analyst, run_context)
        audit = registry.get_agent("AUDITOR").run(ticker_context, analyst, investigator, run_context)
        self.assertEqual("passed", audit["status"])
        self.assertTrue(audit["claim_validation"]["passed"])
        self.assertTrue(audit["citation_validation"]["passed"])

    def test_auditor_fails_unsupported_claims(self):
        registry = build_default_agent_registry()
        ticker_context = ResearchContextBuilder(config()).build_ticker_context("TEST")
        analyst = {"claims": [{"claim_id": "bad", "claim_text": "Unsupported", "evidence_ids": [], "source_paths": []}], "citations": []}
        investigator = {"claims": [], "citations": [], "risk_evidence_summary": []}
        audit = registry.get_agent("AUDITOR").run(ticker_context, analyst, investigator, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        self.assertEqual("failed", audit["status"])
        self.assertFalse(audit["claim_validation"]["passed"])


if __name__ == "__main__":
    unittest.main()

