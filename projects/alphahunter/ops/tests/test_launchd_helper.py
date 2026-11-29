import unittest

from projects.alphahunter.ops.launchd_helper import validate_launchd_template


class LaunchdHelperTests(unittest.TestCase):
    def test_launchd_helper_validates_template_existence(self):
        result = validate_launchd_template()
        self.assertTrue(result["template_exists"])


if __name__ == "__main__":
    unittest.main()
