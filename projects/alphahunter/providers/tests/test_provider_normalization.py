import sys
import unittest
from pathlib import Path


PROVIDERS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from normalization.schema_validator import validate_record


class ProviderNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.provider = MockProvider()

    def _results(self):
        return [
            ("company.schema.json", self.provider.get_company_profile("TEST")),
            ("security.schema.json", self.provider.get_security("TEST")),
            ("daily_price.schema.json", self.provider.get_price_history("TEST", "2026-05-28", "2026-05-29")),
            ("quarterly_fundamentals.schema.json", self.provider.get_quarterly_fundamentals("TEST")),
            ("annual_fundamentals.schema.json", self.provider.get_annual_fundamentals("TEST")),
            ("earnings_event.schema.json", self.provider.get_earnings_events("TEST")),
            ("earnings_transcript.schema.json", self.provider.get_earnings_transcripts("TEST")),
            ("news_event.schema.json", self.provider.get_news("TEST", "2026-05-01", "2026-05-30")),
            ("analyst_event.schema.json", self.provider.get_analyst_events("TEST")),
            ("institutional_holding.schema.json", self.provider.get_institutional_holdings("TEST")),
            ("insider_transaction.schema.json", self.provider.get_insider_transactions("TEST")),
        ]

    def test_normalized_mock_outputs_validate_against_phase_1_schemas(self):
        for schema_name, result in self._results():
            records = result.data if isinstance(result.data, list) else [result.data]
            for record in records:
                with self.subTest(schema=schema_name, id=record["id"]):
                    self.assertEqual([], validate_record(record, schema_name))

    def test_every_normalized_record_has_source_reference_and_data_quality(self):
        for _, result in self._results():
            records = result.data if isinstance(result.data, list) else [result.data]
            for record in records:
                with self.subTest(id=record["id"]):
                    self.assertIn("source_reference", record)
                    self.assertIn("data_quality", record)
                    self.assertEqual("mock", record["source_reference"]["source_provider"])
                    self.assertIn("quality_status", record["data_quality"])

    def test_provider_result_metadata_is_populated(self):
        result = self.provider.get_news("TEST", "2026-05-01", "2026-05-30")
        self.assertTrue(result.success)
        self.assertIsNotNone(result.source_reference)
        self.assertIsNotNone(result.data_quality)
        self.assertGreater(result.confidence, 0)
        self.assertEqual(1, result.raw_record_count)
        self.assertEqual(1, result.normalized_record_count)


if __name__ == "__main__":
    unittest.main()
