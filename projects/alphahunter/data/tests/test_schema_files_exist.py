import unittest
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = DATA_DIR / "schemas"
EXAMPLES_DIR = DATA_DIR / "examples"

SCHEMA_FILES = [
    "company.schema.json",
    "security.schema.json",
    "daily_price.schema.json",
    "quarterly_fundamentals.schema.json",
    "annual_fundamentals.schema.json",
    "earnings_event.schema.json",
    "earnings_transcript.schema.json",
    "news_event.schema.json",
    "analyst_event.schema.json",
    "institutional_holding.schema.json",
    "insider_transaction.schema.json",
    "signal.schema.json",
    "score.schema.json",
    "evidence_package.schema.json",
    "research_report.schema.json",
    "data_quality.schema.json",
    "source_reference.schema.json",
]

EXAMPLE_FILES = [
    name.replace(".schema.json", ".example.json") for name in SCHEMA_FILES
]


class SchemaFileExistenceTests(unittest.TestCase):
    def test_all_required_schema_files_exist(self):
        missing = [name for name in SCHEMA_FILES if not (SCHEMAS_DIR / name).exists()]
        self.assertEqual([], missing)

    def test_all_required_example_files_exist(self):
        missing = [name for name in EXAMPLE_FILES if not (EXAMPLES_DIR / name).exists()]
        self.assertEqual([], missing)


if __name__ == "__main__":
    unittest.main()
