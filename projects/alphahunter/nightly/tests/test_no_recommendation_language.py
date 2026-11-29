import unittest

from projects.alphahunter.nightly.report import DISCLAIMER, contains_banned_language
from projects.alphahunter.nightly.calibration.report_diagnostics import CALIBRATION_DISCLAIMER, contains_banned_language as calibration_contains_banned_language
from projects.alphahunter.nightly.outcomes.outcome_report import OUTCOME_DISCLAIMER, contains_banned_language as outcome_contains_banned_language
from projects.alphahunter.nightly.triage.triage_report import TRIAGE_DISCLAIMER, contains_banned_language as triage_contains_banned_language
from projects.alphahunter.nightly.alerts.alert_renderer import ALERT_DISCLAIMER, contains_banned_language as alert_contains_banned_language
from projects.alphahunter.nightly.universe.universe_report import UNIVERSE_DISCLAIMER, contains_banned_language as universe_contains_banned_language
from projects.alphahunter.nightly.backtest.backtest_report import BACKTEST_DISCLAIMER, contains_banned_language as backtest_contains_banned_language
from projects.alphahunter.nightly.news.news_report import NEWS_DISCLAIMER, contains_banned_language as news_contains_banned_language
from projects.alphahunter.nightly.directional_signals.signal_safety import SIGNAL_DISCLAIMER, run_signal_safety_checks


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_no_recommendation_language_checker_allows_required_disclaimer_only(self):
        self.assertFalse(contains_banned_language(DISCLAIMER))
        self.assertTrue(contains_banned_language("This candidate will outperform."))
        self.assertTrue(contains_banned_language("This is a moonshot."))
        self.assertFalse(calibration_contains_banned_language(CALIBRATION_DISCLAIMER))
        self.assertTrue(calibration_contains_banned_language("This is risk-free."))
        self.assertFalse(outcome_contains_banned_language(OUTCOME_DISCLAIMER))
        self.assertTrue(outcome_contains_banned_language("This will outperform."))
        self.assertFalse(triage_contains_banned_language(TRIAGE_DISCLAIMER))
        self.assertTrue(triage_contains_banned_language("This is risk-free."))
        self.assertFalse(alert_contains_banned_language(ALERT_DISCLAIMER))
        self.assertTrue(alert_contains_banned_language("Enter position now."))
        self.assertFalse(universe_contains_banned_language(UNIVERSE_DISCLAIMER))
        self.assertTrue(universe_contains_banned_language("This ticker is guaranteed."))
        self.assertFalse(backtest_contains_banned_language(BACKTEST_DISCLAIMER))
        self.assertTrue(backtest_contains_banned_language("This will outperform."))
        self.assertFalse(news_contains_banned_language(NEWS_DISCLAIMER))
        self.assertTrue(news_contains_banned_language("trade now"))
        self.assertTrue(run_signal_safety_checks({"summary": {"enabled": True}, "signals": [{"ticker": "TEST", "signal": "BUY", "manual_confirmation_required": True, "no_trade_execution": True, "no_broker_integration": True}], "disclaimer": SIGNAL_DISCLAIMER})["passed"])
        self.assertFalse(run_signal_safety_checks({"summary": {"enabled": True}, "signals": [{"ticker": "TEST", "signal": "BUY", "signal_reason": "execute buy", "manual_confirmation_required": True, "no_trade_execution": True, "no_broker_integration": True}]})["passed"])


if __name__ == "__main__":
    unittest.main()
