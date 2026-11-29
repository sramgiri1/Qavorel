import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.alerts.alert_history import load_history, reset_history, update_history, write_history


class AlertHistoryTests(unittest.TestCase):
    def test_history_initializes_updates_and_resets(self):
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "alert_history.json"
            self.assertEqual([], load_history(path))
            alert = {"alert_id": "a1", "alert_type": "score_surge", "ticker": "TEST", "company_name": "Test", "severity": "watch", "priority_score": 60, "summary": "summary", "supporting_fields": {}}
            history = update_history([], [alert], [], "2026-05-31T00:00:00Z")
            self.assertEqual(1, history[0]["times_triggered"])
            write_history(path, history)
            self.assertEqual(1, len(load_history(path)))
            backups = reset_history(path)
            self.assertEqual(1, len(backups))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
