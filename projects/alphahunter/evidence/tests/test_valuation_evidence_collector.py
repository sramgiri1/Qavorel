import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import valuation_evidence_collector
from source_linker import SourceLinker


class ValuationEvidenceCollectorTests(unittest.TestCase):
    def test_valuation_collector_does_not_use_cheap_or_expensive_language(self):
        items = valuation_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        text = " ".join(item.claim.lower() for item in items)
        self.assertIn("valuation reasonableness", text)
        self.assertNotIn("cheap", text)
        self.assertNotIn("expensive", text)


if __name__ == "__main__":
    unittest.main()
