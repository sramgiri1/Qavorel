import json
import tempfile
import unittest
from pathlib import Path

from support import AGENTS_DIR, config
from research_context import ResearchContextBuilder
from agent_exceptions import ResearchContextError


class ResearchContextTests(unittest.TestCase):
    def test_research_context_loads_score_signals_evidence_and_backtest_data(self):
        builder = ResearchContextBuilder(config())
        context = builder.build_ticker_context("TEST")
        self.assertEqual("TEST", context["ticker"])
        self.assertTrue(context["signals"])
        self.assertTrue(context["evidence_package"])
        self.assertTrue(context["backtest_summary"])

    def test_research_context_blocks_missing_evidence_package(self):
        cfg = dict(config())
        with tempfile.TemporaryDirectory() as tempdir:
            missing_index = Path(tempdir) / "missing_index.json"
            missing_index.write_text(json.dumps({"packages": [{"ticker": "TEST", "json_path": str(Path(tempdir) / "missing.json")}]}), encoding="utf-8")
            cfg["evidence_index_file"] = str(missing_index)
            cfg["evidence_package_dir"] = str(Path(tempdir) / "packages")
            builder = ResearchContextBuilder(cfg)
            with self.assertRaises(ResearchContextError):
                builder.build_ticker_context("TEST")


if __name__ == "__main__":
    unittest.main()

