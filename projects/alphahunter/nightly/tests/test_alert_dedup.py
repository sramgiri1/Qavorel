import unittest

from projects.alphahunter.nightly.alerts.alert_config import load_alert_config
from projects.alphahunter.nightly.alerts.alert_dedup import apply_deduplication


class AlertDedupTests(unittest.TestCase):
    def test_dedup_suppresses_repeated_alert_and_allows_severity_increase(self):
        config = load_alert_config()
        history = [{
            "ticker": "TEST",
            "alert_type": "score_surge",
            "last_seen_at": "2026-05-30T00:00:00Z",
            "last_severity": "watch",
            "last_priority_score": 60,
        }]
        alert = {"ticker": "TEST", "alert_type": "score_surge", "severity": "watch", "priority_score": 62}
        active, suppressed = apply_deduplication([alert], history, config, "2026-05-31T00:00:00Z")
        self.assertEqual(0, len(active))
        self.assertEqual(1, len(suppressed))
        alert2 = {"ticker": "TEST", "alert_type": "score_surge", "severity": "important", "priority_score": 80}
        active, suppressed = apply_deduplication([alert2], history, config, "2026-05-31T00:00:00Z")
        self.assertEqual(1, len(active))
        self.assertEqual(0, len(suppressed))


if __name__ == "__main__":
    unittest.main()
