import unittest

from projects.alphahunter.ops.ops_config import load_ops_config


class OpsConfigTests(unittest.TestCase):
    def test_ops_config_loads(self):
        config = load_ops_config()
        self.assertTrue(config["enabled"])
        self.assertEqual("alphahunter_m13_local_ops_monitoring", config["ops_name"])


if __name__ == "__main__":
    unittest.main()
