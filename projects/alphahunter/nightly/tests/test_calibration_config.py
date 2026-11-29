import unittest

from projects.alphahunter.nightly.calibration.calibration_config import load_calibration_config


class CalibrationConfigTests(unittest.TestCase):
    def test_calibration_config_loads(self):
        config = load_calibration_config()
        self.assertTrue(config["enabled"])
        self.assertEqual("alphahunter_m5_quality_calibration", config["calibration_name"])


if __name__ == "__main__":
    unittest.main()

