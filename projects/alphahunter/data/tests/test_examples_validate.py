import sys
import unittest
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1]
VALIDATORS_DIR = DATA_DIR / "validators"
sys.path.insert(0, str(VALIDATORS_DIR))

from validate_examples import validate_all_examples
from validate_schema import validate_all_schemas


class ExampleValidationTests(unittest.TestCase):
    def test_schemas_validate(self):
        passed = validate_all_schemas()
        self.assertEqual(17, len(passed))

    def test_examples_validate_against_matching_schemas(self):
        passed = validate_all_examples()
        self.assertEqual(17, len(passed))


if __name__ == "__main__":
    unittest.main()
