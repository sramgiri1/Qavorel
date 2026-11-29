import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_preview import render_digest_preview

from digest_test_helpers import make_digest_config


class DigestPreviewTests(unittest.TestCase):
    def test_digest_preview_writes_preview_html(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            result = render_digest_preview(fixture["config_path"])
            self.assertTrue(result["success"])
            self.assertTrue((fixture["digest"] / "previews" / "latest_preview.html").exists())


if __name__ == "__main__":
    unittest.main()
