import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.nightly import run
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.tests.outcome_test_helpers import fake_scanner_result
from projects.alphahunter.nightly.tests.universe_m9_test_helpers import mock_enrichment, write_universe_fixture
from projects.alphahunter.nightly.universe.universe_builder import UniverseBuilder
from projects.alphahunter.nightly.universe.universe_integration import apply_m9_universe_to_scanner_config


class UniverseIntegrationM9Tests(unittest.TestCase):
    def test_scanner_can_use_final_universe_and_fallback(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            config_path = write_universe_fixture(temp)
            result = UniverseBuilder(config_path, mock_enrichment=mock_enrichment()).run()
            nightly = load_config()
            nightly["fallback_universe_file"] = "projects/alphahunter/nightly/config/universe_seed.csv"
            nightly["universe_config_file"] = str(config_path)
            updated, selected = apply_m9_universe_to_scanner_config(nightly, config_path, force_use=True)
            self.assertEqual(result["output_paths"]["final_compat_universe_csv"], selected)
            self.assertTrue(Path(updated["universe_file"]).exists())
            missing_config = load_config()
            missing_config["universe_config_file"] = str(config_path)
            Path(result["output_paths"]["final_compat_universe_csv"]).unlink()
            updated, selected = apply_m9_universe_to_scanner_config(missing_config, config_path)
            self.assertIn("universe_seed.csv", updated["universe_file"])

    def test_runner_build_universe_and_disable_m9_paths(self):
        with tempfile.TemporaryDirectory() as tempdir:
            temp = Path(tempdir)
            universe_config_path = write_universe_fixture(temp)
            nightly = load_config()
            nightly["use_calibration"] = False
            nightly["use_outcome_tracking"] = False
            nightly["use_watchlist_triage"] = False
            nightly["use_smart_alerts"] = False
            nightly["use_news_catalyst_lite"] = False
            nightly["universe_config_file"] = str(universe_config_path)
            nightly_path = temp / "nightly.json"
            nightly_path.write_text(json.dumps(nightly), encoding="utf-8")
            fake = fake_scanner_result(temp)
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_universe_build", return_value={"summary": {"eligible_count": 2}, "output_paths": {}}):
                self.assertEqual(0, run.main([str(nightly_path), "--build-universe"]))
            with patch.object(run, "NightlyScanner", return_value=FakeScanner(fake)), patch.object(run, "run_universe_build") as build:
                self.assertEqual(0, run.main([str(nightly_path), "--disable-m9-universe"]))
                build.assert_not_called()


class FakeScanner:
    def __init__(self, result):
        self.result = result

    def run(self):
        return self.result


if __name__ == "__main__":
    unittest.main()
