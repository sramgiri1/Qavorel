import unittest

from projects.alphahunter.nightly.technical_indicators.technical_types import OHLCVRecord, TechnicalCompositeRecord


class TechnicalTypesTests(unittest.TestCase):
    def test_types_serialize(self):
        record = OHLCVRecord(date="2026-01-01", open=1, high=2, low=1, close=2, volume=100)
        composite = TechnicalCompositeRecord(ticker="ABC", company_name="ABC Inc.", technical_composite_score=72)
        self.assertEqual("ABC", composite.to_dict()["ticker"])
        self.assertEqual(2, record.to_dict()["close"])


if __name__ == "__main__":
    unittest.main()

