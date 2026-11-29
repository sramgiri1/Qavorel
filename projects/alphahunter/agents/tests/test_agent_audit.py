import tempfile
import unittest
from pathlib import Path

from support import GENERATED_AT
from agent_audit import audit_timestamp, file_hash, stable_hash, write_audit_file
from agent_types import AgentAuditRecord


class AgentAuditTests(unittest.TestCase):
    def test_agent_audit_file_is_created(self):
        with tempfile.TemporaryDirectory() as tempdir:
            source = Path(tempdir) / "source.json"
            source.write_text("{}", encoding="utf-8")
            record = AgentAuditRecord(
                agent_run_name="test",
                agent_version="1.0.0",
                generated_at=GENERATED_AT,
                config_hash=stable_hash({"a": 1}),
                input_file_hashes={"source": file_hash(source)},
                agents_run=["SCOUT"],
                candidates_selected=1,
                reports_generated=1,
                reports_failed=0,
                human_review_items_created=1,
                claim_check_summary={},
                citation_check_summary={},
                banned_language_summary={},
                safety_check_summary={},
                data_quality_summary={},
                warnings=[],
                errors=[],
            )
            path = write_audit_file(record, Path(tempdir) / "research")
            self.assertTrue(path.exists())
            self.assertIn(audit_timestamp(GENERATED_AT), path.name)


if __name__ == "__main__":
    unittest.main()
