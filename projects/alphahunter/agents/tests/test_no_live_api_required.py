import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_runner import run_research_agents
from support import AGENTS_DIR, GENERATED_AT


class NoLiveApiRequiredTests(unittest.TestCase):
    def test_no_live_api_or_model_api_keys_are_required(self):
        with tempfile.TemporaryDirectory() as tempdir:
            with patch.object(socket, "socket", side_effect=AssertionError("network call attempted")):
                result = run_research_agents(
                    config_path=AGENTS_DIR / "config" / "agent_config.example.json",
                    output_dir=Path(tempdir) / "research",
                    generated_at=GENERATED_AT,
                )
        self.assertEqual(0, result.reports_failed)
        self.assertGreaterEqual(result.reports_generated, 1)

    def test_no_trading_functionality_is_added(self):
        source = "\n".join(path.read_text(encoding="utf-8") for path in AGENTS_DIR.glob("*.py"))
        self.assertNotIn("place_order", source)
        self.assertNotIn("execute_trade", source)
        self.assertNotIn("broker", source.lower())


if __name__ == "__main__":
    unittest.main()

