import unittest

from projects.alphahunter.nightly.universe.universe_config import load_universe_config, load_universe_rules


class UniverseConfigM9Tests(unittest.TestCase):
    def test_universe_config_and_rules_load(self):
        config = load_universe_config()
        rules = load_universe_rules(config)
        self.assertEqual("alphahunter_m9_expanded_universe", config["universe_name"])
        self.assertIn("excluded_security_keywords", rules)


if __name__ == "__main__":
    unittest.main()
