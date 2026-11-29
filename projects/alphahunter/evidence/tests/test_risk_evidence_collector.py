import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import risk_evidence_collector
from source_linker import SourceLinker


class RiskEvidenceCollectorTests(unittest.TestCase):
    def test_risk_collector_explains_applied_risk_penalties(self):
        items = risk_evidence_collector.collect(bundle("MOCKA"), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        claims = [item.claim for item in items]
        self.assertTrue(any("Risk penalty was applied because" in claim for claim in claims))
        self.assertTrue(all(item.evidence_category in {"negative", "neutral"} for item in items))


if __name__ == "__main__":
    unittest.main()
