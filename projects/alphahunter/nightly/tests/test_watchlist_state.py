import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.watchlist_state import update_watchlist_state
from projects.alphahunter.nightly.tests.test_score_history import _with_brain
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class WatchlistStateTests(unittest.TestCase):
    def test_watchlist_state_updates(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = load_brain_config()
            config["history"]["state_dir"] = str(Path(tempdir) / "state")
            path = update_watchlist_state([_with_brain(_candidate("TEST", 80), 1)], config, "2026-05-30T12:00:00Z", 25)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("active_top_25", payload["watchlist"][0]["status"])
            self.assertEqual(1, payload["watchlist"][0]["times_in_top_25"])


if __name__ == "__main__":
    unittest.main()

