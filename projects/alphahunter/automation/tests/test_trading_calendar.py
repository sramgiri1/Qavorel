import unittest
from datetime import date, datetime

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.automation.trading_calendar import is_trading_day, should_run_today, target_run_datetime


class TradingCalendarTests(unittest.TestCase):
    def test_trading_calendar_skips_weekends(self):
        trading, reason = is_trading_day(date(2026, 5, 30), load_config())
        self.assertFalse(trading)
        self.assertEqual("weekend", reason)

    def test_trading_calendar_skips_configured_holidays(self):
        trading, reason = is_trading_day(date(2026, 1, 1), load_config())
        self.assertFalse(trading)
        self.assertEqual("market_holiday", reason)

    def test_trading_calendar_skips_2027_new_year(self):
        trading, reason = is_trading_day(date(2027, 1, 1), load_config())
        self.assertFalse(trading)
        self.assertEqual("market_holiday", reason)

    def test_trading_calendar_allows_weekdays_and_force_override(self):
        config = load_config()
        trading, reason = is_trading_day(date(2026, 1, 2), config)
        self.assertTrue(trading)
        self.assertIsNone(reason)
        forced, forced_reason = is_trading_day(date(2026, 5, 30), config, force=True)
        self.assertTrue(forced)
        self.assertIsNone(forced_reason)

    def test_target_run_time_is_one_hour_before_open(self):
        target = target_run_datetime(date(2026, 1, 2), load_config())
        self.assertEqual(8, target.hour)
        self.assertEqual(30, target.minute)


if __name__ == "__main__":
    unittest.main()

