import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.outcomes.selection_recorder import load_candidate_diagnostics, load_current_candidates, record_selections
from projects.alphahunter.nightly.tests.outcome_test_helpers import write_outcome_fixture
from projects.alphahunter.nightly.outcomes.outcome_config import load_outcome_config


class SelectionRecorderTests(unittest.TestCase):
    def test_selection_recorder_records_top_25_and_handles_missing_diagnostics(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_outcome_fixture(Path(tempdir))
            config = load_outcome_config(config_path)
            candidates = load_current_candidates(config)
            selections = record_selections(candidates, {}, config, "2026-05-30T12:00:00Z")
            self.assertEqual(1, len(selections))
            self.assertEqual("TEST", selections[0]["ticker"])
            self.assertIn("candidate diagnostics unavailable", selections[0]["notes"])
            diagnostics = load_candidate_diagnostics(config)
            self.assertEqual("reasonable_candidate", diagnostics["TEST"]["quality_status"])


if __name__ == "__main__":
    unittest.main()
