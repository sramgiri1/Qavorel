import unittest
from unittest.mock import patch

from projects.alphahunter.nightly.outcomes.price_tracker import PriceTracker
from projects.alphahunter.nightly.tests.outcome_test_helpers import price_rows


class PriceTrackerTests(unittest.TestCase):
    def test_price_tracker_uses_mocked_prices(self):
        tracker = PriceTracker(price_data={"TEST": price_rows()})
        latest = tracker.latest_available_close("TEST")
        self.assertEqual("2026-06-07", latest.date)
        self.assertEqual(17.0, latest.price)

    def test_price_tracker_handles_missing_price(self):
        tracker = PriceTracker(price_data={}, allow_fetch=False)
        self.assertIsNone(tracker.latest_available_close("MISSING"))
        self.assertTrue(tracker.warnings)

    def test_price_tracker_fetch_defaults_to_cache_only_with_zero_fmp_budget(self):
        with patch("projects.alphahunter.nightly.outcomes.price_tracker.ProviderRouterDataFetcher") as fetcher_cls:
            fetcher = fetcher_cls.return_value
            fetcher.fetch.return_value.price_history = []
            tracker = PriceTracker(provider_config_file="provider.json", price_data={})
            tracker.get_price_series("TEST")
        fetcher_cls.assert_called_once()
        kwargs = fetcher_cls.call_args.kwargs
        self.assertEqual("cache-only", kwargs["provider_mode"])
        self.assertEqual(0, kwargs["max_fmp_calls"])


if __name__ == "__main__":
    unittest.main()
