import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.tests.triage_test_helpers import triage_candidate
from projects.alphahunter.nightly.triage.watchlist_memory import load_memory, reset_memory, update_memory, write_memory


class WatchlistMemoryTests(unittest.TestCase):
    def test_watchlist_memory_initializes_and_updates_existing_ticker(self):
        memory = update_memory([], [triage_candidate()], {"TEST": ["new_entrants", "confirmed_watchlist"]}, "2026-05-31T00:00:00Z")
        self.assertEqual(1, len(memory))
        self.assertEqual(1, memory[0]["times_in_new_entrants"])
        memory = update_memory(memory, [triage_candidate()], {"TEST": ["confirmed_watchlist"]}, "2026-06-01T00:00:00Z")
        self.assertEqual(2, memory[0]["days_seen"])

    def test_watchlist_memory_write_load_and_reset(self):
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "memory.json"
            write_memory(path, [{"ticker": "TEST"}])
            self.assertEqual("TEST", load_memory(path)[0]["ticker"])
            backups = reset_memory(path)
            self.assertTrue(backups)


if __name__ == "__main__":
    unittest.main()
