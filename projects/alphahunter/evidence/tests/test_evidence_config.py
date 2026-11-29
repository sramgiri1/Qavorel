import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EVIDENCE_DIR

sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_config import load_claim_templates, load_evidence_config, load_evidence_type_definitions


class EvidenceConfigTests(unittest.TestCase):
    def test_evidence_config_loads_successfully(self):
        config = load_evidence_config()
        self.assertEqual("1.0.0", config["evidence_version"])
        self.assertIn(config["build_scope"], {"all_scored", "top_n", "tickers"})
        self.assertTrue(config["include_source_references"])

    def test_type_definitions_and_claim_templates_load(self):
        definitions = load_evidence_type_definitions()
        templates = load_claim_templates()
        self.assertIn("growth", definitions)
        self.assertIn("risk", definitions)
        self.assertIn("growth", templates)
        self.assertIn("missing_data", templates)


if __name__ == "__main__":
    unittest.main()
