import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import acceleration_evidence_collector
from source_linker import SourceLinker


class AccelerationEvidenceCollectorTests(unittest.TestCase):
    def test_acceleration_collector_produces_acceleration_evidence(self):
        items = acceleration_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        self.assertTrue(any(item.signal_name == "revenue_growth_acceleration_3q" for item in items))
        self.assertTrue(any("Acceleration Score" in item.claim for item in items))


if __name__ == "__main__":
    unittest.main()
