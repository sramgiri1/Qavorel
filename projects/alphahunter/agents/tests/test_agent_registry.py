import unittest

from agent_registry import AgentRegistry, build_default_agent_registry


class AgentRegistryTests(unittest.TestCase):
    def test_agent_registry_registers_all_six_agents(self):
        registry = build_default_agent_registry()
        self.assertEqual(["ANALYST", "AUDITOR", "INVESTIGATOR", "ORACLE", "RELAY", "SCOUT"], registry.list_agents())
        self.assertTrue(registry.validate_agent_output("SCOUT", {"status": "passed"}))

    def test_agent_registry_loads_definitions(self):
        registry = build_default_agent_registry()
        definitions = registry.load_agent_definitions()
        self.assertIn("SCOUT", definitions)
        self.assertIn("Forbidden Actions", definitions["SCOUT"])

    def test_custom_agent_can_be_registered_and_retrieved(self):
        registry = AgentRegistry()
        agent = object()
        registry.register_agent("DUMMY", agent)
        self.assertIs(agent, registry.get_agent("DUMMY"))


if __name__ == "__main__":
    unittest.main()
