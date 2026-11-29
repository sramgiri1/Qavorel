import unittest

from projects.alphahunter.nightly.alerts.alert_config import load_alert_config
from projects.alphahunter.nightly.alerts.alert_priority import priority_score, severity_for_priority
from projects.alphahunter.nightly.tests.alert_test_helpers import alert_context


class AlertPriorityTests(unittest.TestCase):
    def test_priority_and_severity_mapping(self):
        config = load_alert_config()
        strong = priority_score("high_score_new_entrant", alert_context(brain_v2_score=95, current_rank=1), config)
        weak = priority_score("strong_new_entrant", alert_context(brain_v2_score=70, current_rank=20, risk_flags=["low_liquidity"]), config)
        self.assertGreater(strong, weak)
        self.assertEqual("critical", severity_for_priority(95, config))
        self.assertEqual("important", severity_for_priority(80, config))
        self.assertEqual("watch", severity_for_priority(60, config))
        self.assertEqual("info", severity_for_priority(20, config))


if __name__ == "__main__":
    unittest.main()
