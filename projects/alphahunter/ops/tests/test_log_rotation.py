import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.log_rotation import rotate_logs

from ops_test_helpers import make_ops_config


class LogRotationTests(unittest.TestCase):
    def test_log_rotation_rotates_large_log_file(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            cron_log = Path(config["paths"]["automation_output_dir"]) / "cron.log"
            cron_log.parent.mkdir(parents=True, exist_ok=True)
            cron_log.write_text("x" * 1024, encoding="utf-8")
            result = rotate_logs(config)
        self.assertTrue(result["rotated"])


if __name__ == "__main__":
    unittest.main()
