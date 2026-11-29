import unittest

from support import banned_language_config, config, human_review_rules


class AgentConfigTests(unittest.TestCase):
    def test_agent_config_loads_successfully(self):
        cfg = config()
        self.assertEqual("alphahunter_research_agents_v1", cfg["agent_run_name"])
        self.assertEqual("deterministic", cfg["mode"])
        self.assertTrue(cfg["candidate_selection"]["require_evidence_package"])
        self.assertTrue(cfg["safety"]["require_claim_citations"])

    def test_banned_language_and_human_review_rules_load(self):
        banned = banned_language_config()
        rules = human_review_rules()
        self.assertIn("buy", banned["banned_terms"])
        self.assertIn("research candidate", banned["allowed_alternatives"])
        self.assertEqual("required", rules["default_oracle_report_status"])
        self.assertTrue(rules["required_when"]["oracle_report_generated"])


if __name__ == "__main__":
    unittest.main()

