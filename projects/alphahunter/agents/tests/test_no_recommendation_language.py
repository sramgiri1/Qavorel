import json
import tempfile
import unittest
from pathlib import Path

from agent_runner import run_research_agents
from report_safety import banned_language_hits
from support import AGENTS_DIR, GENERATED_AT


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_banned_recommendation_language_appears_in_agent_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            output_dir = Path(tempdir) / "research"
            result = run_research_agents(
                config_path=AGENTS_DIR / "config" / "agent_config.example.json",
                output_dir=output_dir,
                generated_at=GENERATED_AT,
            )
            output_text = "\n".join(path.read_text(encoding="utf-8") for path in output_dir.rglob("*") if path.is_file())
        self.assertEqual([], banned_language_hits(output_text))
        self.assertEqual(0, result.reports_failed)


if __name__ == "__main__":
    unittest.main()
