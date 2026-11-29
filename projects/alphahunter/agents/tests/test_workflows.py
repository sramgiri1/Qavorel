import unittest

from support import workflow


class WorkflowTests(unittest.TestCase):
    def test_workflow_files_define_expected_steps(self):
        daily = workflow("daily_research.workflow.json")
        deep_dive = workflow("candidate_deep_dive.workflow.json")
        audit = workflow("research_audit.workflow.json")
        relay = workflow("relay_digest.workflow.json")
        self.assertIn("run Scout", daily["steps"])
        self.assertIn("run Oracle", " ".join(deep_dive["steps"]))
        self.assertIn("run claim checker", audit["steps"])
        self.assertIn("generate daily digest", relay["steps"])


if __name__ == "__main__":
    unittest.main()

