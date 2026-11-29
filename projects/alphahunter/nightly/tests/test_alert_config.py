import unittest

from projects.alphahunter.nightly.alerts.alert_config import alerts_enabled, load_alert_config


class AlertConfigTests(unittest.TestCase):
    def test_alert_config_loads(self):
        config = load_alert_config()
        self.assertEqual("alphahunter_m8_smart_alerts", config["alert_name"])
        self.assertTrue(alerts_enabled({"use_smart_alerts": True}, config))


if __name__ == "__main__":
    unittest.main()
