import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from source_linker import SourceLinker, dedupe_source_references


class SourceLinkerTests(unittest.TestCase):
    def test_source_linker_finds_source_references_from_signals(self):
        input_bundle = bundle()
        result = SourceLinker(GENERATED_AT).link_signal(input_bundle.signals_by_name, "revenue_growth_yoy")
        self.assertTrue(result.source_references)
        self.assertEqual([], result.missing_sources)

    def test_source_linker_deduplicates_source_references(self):
        input_bundle = bundle()
        source = input_bundle.signals_by_name["revenue_growth_yoy"]["source_reference"]
        self.assertEqual(1, len(dedupe_source_references([source, source])))

    def test_source_linker_warns_when_source_reference_is_missing(self):
        result = SourceLinker(GENERATED_AT).link_signal({}, "missing_signal")
        self.assertTrue(result.missing_sources)
        self.assertTrue(result.primary_source_reference["source_id"].startswith("missing_source_"))


if __name__ == "__main__":
    unittest.main()
