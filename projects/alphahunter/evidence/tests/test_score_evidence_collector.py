import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import score_evidence_collector
from source_linker import SourceLinker


class ScoreEvidenceCollectorTests(unittest.TestCase):
    def test_score_collector_produces_total_score_evidence(self):
        items = score_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        self.assertTrue(any("Alpha Score was" in item.claim for item in items))
        self.assertTrue(any(item.evidence_type == "score_component" for item in items))


if __name__ == "__main__":
    unittest.main()
