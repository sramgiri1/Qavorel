import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.score_history import annotate_history, load_previous_state, write_history_and_state
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class ScoreHistoryTests(unittest.TestCase):
    def test_score_history_handles_first_run_and_writes_state(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = _config(tempdir)
            candidates = [_with_brain(_candidate("TEST", 75), 1)]
            paths = write_history_and_state(candidates, "2026-05-30T12:00:00Z", config)
            self.assertTrue(paths["history_snapshot"].exists())
            self.assertTrue(paths["latest_state"].exists())
            self.assertTrue(paths["previous_state"].exists())
            self.assertIn("TEST", load_previous_state(config))

    def test_score_history_detects_score_gainers_and_new_entrants(self):
        previous = {"TEST": {"ticker": "TEST", "previous_score": 60, "previous_brain_v2_rank": 4}}
        candidates = [_with_brain(_candidate("TEST", 70), 1), _with_brain(_candidate("NEW", 72), 2)]
        annotate_history(candidates, previous, 25, 8)
        self.assertTrue(candidates[0]["brain_v2"]["score_gainer"])
        self.assertTrue(candidates[1]["brain_v2"]["new_entrant"])


def _config(tempdir):
    config = load_brain_config()
    config["history"]["history_dir"] = str(Path(tempdir) / "history")
    config["history"]["state_dir"] = str(Path(tempdir) / "state")
    return config


def _with_brain(candidate, rank):
    candidate["brain_v2"] = {"brain_v2_score": candidate["score"], "brain_v2_rank": rank, "current_rank": rank}
    return candidate


if __name__ == "__main__":
    unittest.main()

