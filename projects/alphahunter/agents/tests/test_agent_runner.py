import json
import tempfile
import unittest
from pathlib import Path

from agent_runner import run_research_agents
from support import GENERATED_AT, AGENTS_DIR, config, fixture


class AgentRunnerTests(unittest.TestCase):
    def test_agent_runner_executes_deterministic_chain_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp_path = Path(tempdir)
            cfg = config()
            scores = fixture("mock_agent_input_scores.json")
            (temp_path / "latest_scores.json").write_text(json.dumps(scores), encoding="utf-8")
            (temp_path / "top_50.json").write_text(json.dumps(scores[:50] if isinstance(scores, list) else scores), encoding="utf-8")
            (temp_path / "latest_signals.json").write_text(json.dumps(fixture("mock_agent_input_signals.json")), encoding="utf-8")
            evidence = fixture("mock_agent_input_evidence_package.json")
            (temp_path / "packages").mkdir()
            evidence_path = temp_path / "packages" / "TEST_evidence.json"
            evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
            (temp_path / "latest_evidence_index.json").write_text(json.dumps({"packages": [{"ticker": "TEST", "json_path": str(evidence_path)}]}), encoding="utf-8")
            (temp_path / "latest_backtest_summary.json").write_text(json.dumps(fixture("mock_agent_input_backtest_summary.json")), encoding="utf-8")
            (temp_path / "latest_backtest_result.json").write_text(json.dumps(fixture("mock_agent_input_backtest_summary.json")), encoding="utf-8")
            cfg.update(
                {
                    "score_file": str(temp_path / "latest_scores.json"),
                    "top_score_file": str(temp_path / "top_50.json"),
                    "signal_file": str(temp_path / "latest_signals.json"),
                    "evidence_index_file": str(temp_path / "latest_evidence_index.json"),
                    "evidence_package_dir": str(temp_path / "packages"),
                    "backtest_summary_file": str(temp_path / "latest_backtest_summary.json"),
                    "backtest_result_file": str(temp_path / "latest_backtest_result.json"),
                }
            )
            config_path = temp_path / "agent_config.json"
            config_path.write_text(json.dumps(cfg), encoding="utf-8")
            result = run_research_agents(
                config_path=config_path,
                output_dir=temp_path / "research",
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

