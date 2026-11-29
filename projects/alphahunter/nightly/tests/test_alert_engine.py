import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.alerts.alert_engine import AlertEngine
from projects.alphahunter.nightly.tests.alert_test_helpers import write_alert_fixture


class AlertEngineTests(unittest.TestCase):
    def test_alert_engine_handles_inputs_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_alert_fixture(Path(tempdir))
            result = AlertEngine(config_path).run()
            self.assertGreater(result["summary"]["unsuppressed_alerts"], 0)
            self.assertTrue(Path(result["output_paths"]["latest_alerts_json"]).exists())
            self.assertTrue(Path(result["output_paths"]["latest_alerts_md"]).exists())
            self.assertTrue(Path(result["output_paths"]["latest_alert_summary_json"]).exists())


if __name__ == "__main__":
    unittest.main()
