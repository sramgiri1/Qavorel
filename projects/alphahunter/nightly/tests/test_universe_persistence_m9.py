import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.universe_m9_test_helpers import base_record, write_universe_fixture
from projects.alphahunter.nightly.universe.universe_config import load_universe_config
from projects.alphahunter.nightly.universe.universe_persistence import write_universe_outputs


class UniversePersistenceM9Tests(unittest.TestCase):
    def test_universe_outputs_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = load_universe_config(write_universe_fixture(Path(tempdir)))
            payload = {"generated_at": "2026-05-31T00:00:00Z", "eligible": [base_record()], "excluded": [], "enriched": [base_record()], "cleanup_suggestions": [], "summary": {"generated_at": "2026-05-31T00:00:00Z", "eligible_count": 1, "excluded_count": 0}}
            paths = write_universe_outputs(payload, config)
            self.assertTrue(Path(paths["final_universe_csv"]).exists())
            self.assertTrue(Path(paths["final_compat_universe_csv"]).exists())
            self.assertTrue(Path(paths["final_universe_json"]).exists())
            self.assertTrue(Path(paths["excluded_universe_json"]).exists())
            self.assertTrue(Path(paths["universe_summary_json"]).exists())
            self.assertTrue(Path(paths["universe_report_md"]).exists())


if __name__ == "__main__":
    unittest.main()
