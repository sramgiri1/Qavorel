import json
import sys
import tempfile
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_builder import build_universe
from universe_config import DEFAULT_CONFIG_PATH


class UniverseAuditTests(unittest.TestCase):
    def test_audit_file_explains_inclusion_and_exclusion_by_ticker(self):
        with tempfile.TemporaryDirectory() as output_dir:
            result = build_universe(
                DEFAULT_CONFIG_PATH,
                output_dir=output_dir,
                generated_at="2026-05-30T15:10:00Z",
            )
            audit = json.loads(Path(result.audit_path).read_text(encoding="utf-8"))

        self.assertIn("TEST", audit["filter_results_by_ticker"])
        self.assertIn("MOCKETF", audit["filter_results_by_ticker"])
        test_results = audit["filter_results_by_ticker"]["TEST"]
        etf_results = audit["filter_results_by_ticker"]["MOCKETF"]
        self.assertTrue(all(result["passed"] for result in test_results))
        self.assertIn("security_type_excluded", {result["reason_code"] for result in etf_results})
        self.assertIn("source_references_by_ticker", audit)
        self.assertGreater(len(audit["source_references_by_ticker"]["TEST"]), 0)


if __name__ == "__main__":
    unittest.main()
