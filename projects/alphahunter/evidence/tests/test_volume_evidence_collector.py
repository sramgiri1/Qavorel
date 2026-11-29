import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import GENERATED_AT, EVIDENCE_DIR, bundle

sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from collectors import volume_evidence_collector
from source_linker import SourceLinker


class VolumeEvidenceCollectorTests(unittest.TestCase):
    def test_volume_collector_uses_volume_behavior_language(self):
        items = volume_evidence_collector.collect(bundle(), ClaimBuilder(), SourceLinker(GENERATED_AT), GENERATED_AT)
        text = " ".join(item.claim.lower() for item in items)
        self.assertIn("volume behavior", text)
        self.assertNotIn("institutional accumulation", text)


if __name__ == "__main__":
    unittest.main()
