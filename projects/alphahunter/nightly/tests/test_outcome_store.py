import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.outcomes.outcome_store import OutcomeStore
from projects.alphahunter.nightly.tests.outcome_test_helpers import write_outcome_fixture


class OutcomeStoreTests(unittest.TestCase):
    def test_store_initializes_when_missing_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_outcome_fixture(Path(tempdir))
            config = json.loads(config_path.read_text())
            store = OutcomeStore(config)
            state = store.load()
            self.assertEqual([], state.candidate_outcomes)
            selection = {"selection_id": "TEST_2026-05-30_01", "ticker": "TEST", "selection_date": "2026-05-30"}
            outcomes, history, new = store.add_or_update_selections(state, [selection, selection], "2026-05-30T12:00:00Z")
            self.assertEqual(1, len(outcomes))
            self.assertEqual(1, len(new))
            self.assertEqual(1, len(history))

    def test_store_deduplicates_existing_wrapped_outcomes(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_outcome_fixture(Path(tempdir))
            config = json.loads(config_path.read_text())
            store = OutcomeStore(config)
            selection = {"selection_id": "TEST_2026-05-30_01", "ticker": "TEST", "selection_date": "2026-05-30"}
            state = type("State", (), {"candidate_outcomes": [{"selection": selection}, {"selection": selection}], "selection_history": [], "warnings": []})()
            outcomes, _, new = store.add_or_update_selections(state, [selection], "2026-05-30T12:00:00Z")
            self.assertEqual(1, len(outcomes))
            self.assertEqual(0, len(new))

    def test_store_loads_existing_and_backs_up_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = write_outcome_fixture(Path(tempdir))
            config = json.loads(config_path.read_text())
            store = OutcomeStore(config)
            store.candidate_outcomes_path.parent.mkdir(parents=True, exist_ok=True)
            store.candidate_outcomes_path.write_text("{bad json", encoding="utf-8")
            state = store.load()
            self.assertEqual([], state.candidate_outcomes)
            self.assertTrue(store.warnings)
            self.assertTrue(list(store.candidate_outcomes_path.parent.glob("*corrupt*.json")))


if __name__ == "__main__":
    unittest.main()
