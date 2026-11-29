import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_data_loader import load_digest_data

from digest_test_helpers import make_digest_config


class DigestDataLoaderTests(unittest.TestCase):
    def test_data_loader_normalizes_outputs(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
        self.assertEqual(1, bundle.status.top_25_count)
        self.assertEqual(1, len(bundle.alerts))
        self.assertEqual("TEST", bundle.candidates[0].ticker)

    def test_data_loader_handles_malformed_json_gracefully(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bad_path = fixture["nightly"] / "bad.json"
            bad_path.write_text("{bad", encoding="utf-8")
            fixture["config"]["input_files"]["alerts_json"] = str(bad_path)
            bundle = load_digest_data(fixture["config"])
        self.assertTrue(any("malformed JSON" in error for error in bundle.errors))


if __name__ == "__main__":
    unittest.main()
