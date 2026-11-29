import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import tailwind_evidence_collector
from source_linker import SourceLinker


class TailwindEvidenceCollectorTests(unittest.TestCase):
    def test_tailwind_collector_uses_deterministic_rules_only(self):
        items = tailwind_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        text = " ".join(item.claim.lower() + " " + " ".join(item.notes).lower() for item in items)
        self.assertIn("deterministic", text)
        self.assertNotIn("live news", text)
        self.assertNotIn("ai inference", text)


if __name__ == "__main__":
    unittest.main()
