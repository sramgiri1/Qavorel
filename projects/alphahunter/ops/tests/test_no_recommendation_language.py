import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_safety import find_banned_language
from projects.alphahunter.ops.health_check import run_health_check
from projects.alphahunter.ops.ops_report import OPS_DISCLAIMER, render_ops_markdown

from ops_test_helpers import make_ops_config


class NoRecommendationLanguageTests(unittest.TestCase):
    def test_ops_report_has_no_recommendation_language_outside_disclaimer(self):
        with tempfile.TemporaryDirectory() as tempdir:
            text = render_ops_markdown(run_health_check(make_ops_config(tempdir)))
        scrubbed = text.replace(OPS_DISCLAIMER, "")
        self.assertFalse(find_banned_language(scrubbed))


if __name__ == "__main__":
    unittest.main()
