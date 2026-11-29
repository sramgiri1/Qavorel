import unittest

from agent_registry import build_default_agent_registry
from research_context import ResearchContextBuilder
from support import GENERATED_AT, config


class ScoutAgentTests(unittest.TestCase):
    def test_scout_selects_candidates_deterministically_and_requires_evidence(self):
        builder = ResearchContextBuilder(config())
        global_context = builder.build_global_context()
        global_context["context_builder"] = builder
        scout = build_default_agent_registry().get_agent("SCOUT").run(global_context, {"generated_at": GENERATED_AT, "agent_version": "1.0.0", "config": config()})
        self.assertTrue(scout["candidates"])
        self.assertEqual("TEST", scout["candidates"][0]["ticker"])
        self.assertTrue(scout["candidates"][0]["evidence_package_id"])
        self.assertGreaterEqual(scout["candidates"][0]["alpha_score"], config()["candidate_selection"]["min_alpha_score"])


if __name__ == "__main__":
    unittest.main()

