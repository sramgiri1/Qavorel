import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from collectors import missing_data_collector


class MissingDataCollectorTests(unittest.TestCase):
    def test_missing_data_collector_captures_missing_inputs_and_stale_data(self):
        missing, summary = missing_data_collector.collect(bundle("MOCKA"), ["missing_signal_source"])
        self.assertTrue(missing)
        self.assertIn("missing_signal_source", summary.missing_source_references)
        self.assertTrue(summary.structured_signal_errors)


if __name__ == "__main__":
    unittest.main()
