import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import profitability_evidence_collector
from source_linker import SourceLinker


class ProfitabilityEvidenceCollectorTests(unittest.TestCase):
    def test_profitability_collector_produces_margin_evidence(self):
        items = profitability_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        self.assertTrue(any(item.signal_name == "gross_margin" for item in items))
        self.assertTrue(any("Profitability Score" in item.claim for item in items))


if __name__ == "__main__":
    unittest.main()
