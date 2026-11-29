import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.universe_m9_test_helpers import mock_enrichment, write_universe_fixture
from projects.alphahunter.nightly.universe.universe_builder import UniverseBuilder


class UniverseBuilderM9Tests(unittest.TestCase):
    def test_universe_builder_writes_final_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_universe_fixture(Path(tempdir))
            result = UniverseBuilder(config_path, mock_enrichment=mock_enrichment()).run()
            self.assertGreaterEqual(result["summary"]["eligible_count"], 2)
            self.assertGreater(result["summary"]["excluded_count"], 0)
            self.assertTrue(Path(result["output_paths"]["final_universe_csv"]).exists())
            self.assertTrue(Path(result["output_paths"]["universe_report_md"]).exists())


if __name__ == "__main__":
    unittest.main()
