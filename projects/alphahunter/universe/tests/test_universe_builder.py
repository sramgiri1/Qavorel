import sys
import tempfile
import unittest
from pathlib import Path


UNIVERSE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNIVERSE_DIR))

from universe_builder import build_universe
from universe_config import DEFAULT_CONFIG_PATH


GENERATED_AT = "2026-05-30T15:00:00Z"


class UniverseBuilderTests(unittest.TestCase):
    def build(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        return build_universe(DEFAULT_CONFIG_PATH, output_dir=self.tempdir.name, generated_at=GENERATED_AT)

    def test_common_stocks_can_be_included(self):
        result = self.build()
        included = {record.ticker for record in result.included_records}
        self.assertIn("TEST", included)
        self.assertIn("MOCKA", included)

    def test_expected_exclusions_are_recorded(self):
        result = self.build()
        reasons = {
            record.ticker: {reason["reason_code"] for reason in record.exclusion_reasons}
            for record in result.excluded_records
        }
        expectations = {
            "MOCKETF": "security_type_excluded",
            "MOCKB": "security_type_excluded",
            "MOCKWARRANT": "security_type_excluded",
            "MOCKINACTIVE": "inactive_security",
            "MOCKOTC": "exchange_excluded",
            "MOCKSMALL": "market_cap_below_min",
            "MOCKBIG": "market_cap_above_max",
            "MOCKPENNY": "share_price_below_min",
            "MOCKLOWVOL": "dollar_volume_below_min",
            "MOCKSHORT": "insufficient_price_history",
            "MOCKNOCOMPANY": "missing_company_profile",
            "MOCKNOSECURITY": "missing_security_record",
            "UNKNOWN": "provider_no_data",
        }
        for ticker, expected_reason in expectations.items():
            with self.subTest(ticker=ticker):
                self.assertIn(expected_reason, reasons[ticker])

    def test_build_is_deterministic_with_mock_data(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            result_one = build_universe(DEFAULT_CONFIG_PATH, output_dir=first, generated_at=GENERATED_AT)
            result_two = build_universe(DEFAULT_CONFIG_PATH, output_dir=second, generated_at=GENERATED_AT)
        self.assertEqual(
            [record.to_dict() for record in result_one.included_records],
            [record.to_dict() for record in result_two.included_records],
        )
        self.assertEqual(
            [record.to_dict() for record in result_one.excluded_records],
            [record.to_dict() for record in result_two.excluded_records],
        )


if __name__ == "__main__":
    unittest.main()
