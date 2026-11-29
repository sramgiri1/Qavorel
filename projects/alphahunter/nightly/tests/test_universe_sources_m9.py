import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.universe_m9_test_helpers import write_universe_fixture
from projects.alphahunter.nightly.universe.universe_config import load_universe_config
from projects.alphahunter.nightly.universe.universe_sources import load_source_records, normalize_ticker


class UniverseSourcesM9Tests(unittest.TestCase):
    def test_sources_load_normalize_and_deduplicate(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = load_universe_config(write_universe_fixture(Path(tempdir)))
            records, duplicates, manual_include, manual_exclude, persistent = load_source_records(config)
            self.assertEqual("TEST", normalize_ticker(" test "))
            self.assertIn("TEST", {row["ticker"] for row in records})
            self.assertTrue(duplicates)
            self.assertIn("MANUAL", manual_include)
            self.assertIn("EXCL", manual_exclude)
            self.assertIn("PERS", persistent)


if __name__ == "__main__":
    unittest.main()
