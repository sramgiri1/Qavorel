import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config


class BrainConfigTests(unittest.TestCase):
    def test_brain_config_loads(self):
        config = load_brain_config()
        self.assertTrue(config["enabled"])
        self.assertEqual("alphahunter_brain_v2", config["brain_name"])


if __name__ == "__main__":
    unittest.main()

