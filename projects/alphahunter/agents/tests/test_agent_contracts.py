import unittest

from agent_contracts import make_input_contract, make_output_contract, validate_required_fields
from support import GENERATED_AT


class AgentContractsTests(unittest.TestCase):
    def test_agent_contracts_validate_required_fields(self):
        missing = validate_required_fields({}, "scout_output.schema.json")
        self.assertIn("contract_id", missing)
        self.assertIn("claims", missing)

    def test_input_and_output_contract_helpers_match_contract_shape(self):
        input_contract = make_input_contract("SCOUT", "candidate_slate", ["scores.json"])
        output_contract = make_output_contract(
            agent_name="SCOUT",
            task_id="candidate_slate",
            status="passed",
            generated_at=GENERATED_AT,
            inputs_used=["scores"],
            claims=[],
            citations=[],
            evidence_ids=[],
            source_paths=[],
            confidence=1.0,
        )
        self.assertEqual([], validate_required_fields(input_contract, "scout_input.schema.json"))
        self.assertEqual([], validate_required_fields(output_contract, "scout_output.schema.json"))
        self.assertIn("live_data_fetch", input_contract["forbidden_actions"])


if __name__ == "__main__":
    unittest.main()

