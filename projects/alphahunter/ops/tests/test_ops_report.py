import json
import tempfile
import unittest

from projects.alphahunter.ops.health_check import run_health_check
from projects.alphahunter.ops.ops_report import write_ops_report

from ops_test_helpers import make_ops_config


class OpsReportTests(unittest.TestCase):
    def test_ops_report_json_and_markdown_are_written(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            paths = write_ops_report(config, run_health_check(config))
            summary = json.loads(open(paths["latest_ops_summary_json"], encoding="utf-8").read())
        self.assertTrue(paths["latest_health_json"])
        self.assertTrue(paths["latest_health_md"])
        self.assertEqual("healthy", summary["overall_status"])


if __name__ == "__main__":
    unittest.main()
