import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.ops.digest_health import check_digest_health

from ops_test_helpers import make_ops_config


class DigestHealthTests(unittest.TestCase):
    def test_digest_health_detects_missing_html_digest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            Path(config["paths"]["digest_output_dir"], "latest_email_digest.html").unlink()
            result = check_digest_health(config)
        self.assertEqual("failed", result.status)
        self.assertFalse(result.html_exists)


if __name__ == "__main__":
    unittest.main()
