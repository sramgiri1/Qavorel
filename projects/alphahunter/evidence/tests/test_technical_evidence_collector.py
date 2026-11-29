import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import technical_evidence_collector
from source_linker import SourceLinker


class TechnicalEvidenceCollectorTests(unittest.TestCase):
    def test_technical_collector_produces_moving_average_and_high_evidence(self):
        items = technical_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        names = {item.signal_name for item in items}
        self.assertIn("price_above_50dma", names)
        self.assertIn("distance_from_52_week_high", names)


if __name__ == "__main__":
    unittest.main()
