import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.triage_test_helpers import write_triage_fixture
from projects.alphahunter.nightly.triage.triage_engine import TriageEngine


class TriageEngineTests(unittest.TestCase):
    def test_triage_engine_handles_missing_optional_inputs_and_writes_buckets(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_triage_fixture(Path(tempdir))
            result = TriageEngine(config_path).run()
            self.assertGreater(result["summary"]["review_queue_count"], 0)
            self.assertTrue(Path(result["output_paths"]["bucket_new_entrants"]).exists())
            self.assertTrue(Path(result["output_paths"]["latest_triage_report_md"]).exists())


if __name__ == "__main__":
    unittest.main()
