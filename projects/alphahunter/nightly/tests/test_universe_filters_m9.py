import unittest

from projects.alphahunter.nightly.universe.universe_config import load_universe_config, load_universe_rules
from projects.alphahunter.nightly.universe.universe_filters import apply_universe_filters
from projects.alphahunter.nightly.tests.universe_m9_test_helpers import base_record


class UniverseFiltersM9Tests(unittest.TestCase):
    def setUp(self):
        self.config = load_universe_config()
        self.rules = load_universe_rules(self.config)

    def _codes(self, record):
        passed, exclusions = apply_universe_filters(record, self.config, self.rules)
        return passed, {item["reason_code"] for item in exclusions}

    def test_blank_duplicate_manual_and_persistent_filters(self):
        self.assertIn("blank_ticker", self._codes(base_record(ticker=""))[1])
        self.assertIn("manual_exclude", self._codes(base_record(manually_excluded=True))[1])
        self.assertIn("persistent_exclusion", self._codes(base_record(persistent_exclusion=True))[1])

    def test_security_type_exchange_and_spac_filters(self):
        self.assertIn("etf_or_fund", self._codes(base_record(company_name="Example ETF Fund"))[1])
        self.assertIn("preferred_or_warrant_or_unit", self._codes(base_record(ticker="TEST.W"))[1])
        self.assertIn("otc_or_pink", self._codes(base_record(exchange="OTC"))[1])
        self.assertIn("spac_like", self._codes(base_record(company_name="Example Acquisition Corp"))[1])

    def test_price_market_cap_liquidity_history_and_quality_filters(self):
        self.assertFalse(self._codes(base_record(latest_price=1))[0])
        self.assertFalse(self._codes(base_record(market_cap=100))[0])
        self.assertFalse(self._codes(base_record(market_cap=100_000_000_000))[0])
        self.assertFalse(self._codes(base_record(average_dollar_volume_30d=1))[0])
        self.assertFalse(self._codes(base_record(price_history_days=2))[0])
        passed, codes = self._codes(base_record(provider_quality_score=0.2))
        self.assertTrue(passed)
        self.assertIn("low_data_quality", codes)

    def test_manual_include_bypasses_soft_numeric_filters_only(self):
        passed, codes = self._codes(base_record(manually_included=True, market_cap=100_000_000_000, average_dollar_volume_30d=1))
        self.assertTrue(passed)
        passed, codes = self._codes(base_record(manually_included=True, company_name="Example ETF Fund"))
        self.assertFalse(passed)


if __name__ == "__main__":
    unittest.main()
