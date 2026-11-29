import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import growth_evidence_collector
from source_linker import SourceLinker


class GrowthEvidenceCollectorTests(unittest.TestCase):
    def test_growth_collector_produces_revenue_growth_evidence(self):
        items = growth_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        self.assertTrue(any(item.signal_name == "revenue_growth_yoy" for item in items))
        self.assertTrue(any(item.evidence_category == "positive" for item in items))


if __name__ == "__main__":
    unittest.main()
