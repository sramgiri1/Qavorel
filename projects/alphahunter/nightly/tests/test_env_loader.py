import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly.providers.env_loader import env_status, load_provider_env, parse_env_file


class EnvLoaderTests(unittest.TestCase):
    def test_env_loader_loads_env_file_without_printing_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("ALPHAHUNTER_TEST_ENV_KEY=secret_value\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("ALPHAHUNTER_TEST_ENV_KEY", None)
                buffer = io.StringIO()
                with redirect_stdout(buffer):
                    status = load_provider_env(["ALPHAHUNTER_TEST_ENV_KEY"], cwd=directory)
                self.assertEqual("present", status["ALPHAHUNTER_TEST_ENV_KEY"])
                self.assertEqual("secret_value", os.environ["ALPHAHUNTER_TEST_ENV_KEY"])
                self.assertNotIn("secret_value", buffer.getvalue())

    def test_os_env_overrides_dotenv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("ALPHAHUNTER_TEST_ENV_OVERRIDE=from_file\n", encoding="utf-8")
            with patch.dict(os.environ, {"ALPHAHUNTER_TEST_ENV_OVERRIDE": "from_os"}, clear=False):
                load_provider_env(["ALPHAHUNTER_TEST_ENV_OVERRIDE"], cwd=directory)
                self.assertEqual("from_os", os.environ["ALPHAHUNTER_TEST_ENV_OVERRIDE"])

    def test_parse_env_file_handles_quotes_and_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("# comment\nA='one'\nB=\"two\"\n", encoding="utf-8")
            self.assertEqual({"A": "one", "B": "two"}, parse_env_file(path))

    def test_env_status_reports_missing_present_invalid(self):
        with patch.dict(os.environ, {"PRESENT_KEY": "abc", "INVALID_KEY": "your_key_here"}, clear=False):
            self.assertEqual("present", env_status("PRESENT_KEY"))
            self.assertEqual("invalid format", env_status("INVALID_KEY"))
            self.assertEqual("missing", env_status("MISSING_KEY_FOR_TEST"))


if __name__ == "__main__":
    unittest.main()
