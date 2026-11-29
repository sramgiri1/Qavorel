import tempfile
import unittest
from pathlib import Path

from agent_runner import run_research_agents
from support import GENERATED_AT, AGENTS_DIR


class AgentRunnerTests(unittest.TestCase):
    def test_agent_runner_executes_deterministic_chain_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            result = run_research_agents(
                config_path=AGENTS_DIR / "config" / "agent_config.example.json",
                output_dir=Path(tempdir) / "research",
                generated_at=GENERATED_AT,
            )
            output_dir = Path(tempdir) / "research"
            self.assertEqual(0, result.reports_failed)
            self.assertTrue((output_dir / "candidates" / "latest_candidate_slate.json").exists())
            self.assertTrue(list((output_dir / "memos").glob("*_analyst_memo.json")))
            self.assertTrue(list((output_dir / "audits").glob("*_audit_report.json")))
            self.assertTrue(list((output_dir / "reports").glob("*_research_report.json")))
            self.assertTrue((output_dir / "digests" / "latest_daily_digest.json").exists())
            self.assertTrue((output_dir / "latest_agent_run_summary.json").exists())
            self.assertTrue((output_dir / "latest_agent_run_errors.json").exists())
            self.assertTrue((output_dir / "latest_agent_run_summary.md").exists())


if __name__ == "__main__":
    unittest.main()

