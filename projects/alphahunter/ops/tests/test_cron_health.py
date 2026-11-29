import tempfile
import unittest

from projects.alphahunter.ops.cron_health import check_cron_health

from ops_test_helpers import make_ops_config


class CronHealthTests(unittest.TestCase):
    def test_cron_health_handles_missing_cron_log_with_warning(self):
        with tempfile.TemporaryDirectory() as tempdir:
            result = check_cron_health(make_ops_config(tempdir))
        self.assertEqual("warning", result["status"])
        self.assertTrue(result["cron_example_exists"])


if __name__ == "__main__":
    unittest.main()
