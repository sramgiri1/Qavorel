import json
import sys
import tempfile
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = UNIVERSE_DIR.parent
DATA_VALIDATORS_DIR = ALPHAHUNTER_DIR / "data" / "validators"
sys.path.insert(0, str(UNIVERSE_DIR))
sys.path.insert(0, str(DATA_VALIDATORS_DIR))

from validate_schema import validate_instance
from universe_builder import DISCLAIMER, build_universe
from universe_config import DEFAULT_CONFIG_PATH


class UniverseOutputSchemaTests(unittest.TestCase):
    def test_output_files_are_created_and_records_match_universe_schema(self):
        with tempfile.TemporaryDirectory() as output_dir:
            result = build_universe(
                DEFAULT_CONFIG_PATH,
                output_dir=output_dir,
                generated_at="2026-05-30T15:20:00Z",
            )
            paths = {name: Path(path) for name, path in result.output_paths.items()}
            for name in ["latest_universe", "latest_exclusions", "latest_summary", "latest_universe_md", "audit"]:
                with self.subTest(output=name):
                    self.assertTrue(paths[name].exists())

            schema = json.loads((UNIVERSE_DIR / "universe_record.schema.json").read_text(encoding="utf-8"))
            included = json.loads(paths["latest_universe"].read_text(encoding="utf-8"))
            exclusions = json.loads(paths["latest_exclusions"].read_text(encoding="utf-8"))
            for record in included + exclusions:
                validate_instance(record, schema, current_schema=schema)

            markdown = paths["latest_universe_md"].read_text(encoding="utf-8")
            summary = json.loads(paths["latest_summary"].read_text(encoding="utf-8"))
            self.assertIn(DISCLAIMER, markdown)
            self.assertIn("not investment advice", summary["disclaimer"])


if __name__ == "__main__":
    unittest.main()
