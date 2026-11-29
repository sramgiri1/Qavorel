import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import ALPHAHUNTER_DIR, GENERATED_AT, PROVIDERS_DIR, SIGNALS_DIR, make_temp_signal_config

for path in [SIGNALS_DIR, PROVIDERS_DIR]:
    sys.path.insert(0, str(path))

from normalization.schema_validator import validate_record
from signal_engine import calculate_signals


class SignalOutputSchemaTests(unittest.TestCase):
    def test_signal_outputs_validate_against_phase1_signal_schema(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            result = calculate_signals(config_path, output_dir=Path(tempdir) / "signals", generated_at=GENERATED_AT)
        for signal in result.signals:
            with self.subTest(signal=signal["signal_name"]):
                self.assertEqual([], validate_record(signal, "signal.schema.json"))

    def test_output_files_are_created_and_include_disclaimer(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config_path = make_temp_signal_config(tempdir)
            result = calculate_signals(config_path, output_dir=Path(tempdir) / "signals", generated_at=GENERATED_AT)
            for path in result.output_paths.values():
                self.assertTrue(Path(path).exists())
            markdown = Path(result.output_paths["latest_signals_md"]).read_text(encoding="utf-8")
            self.assertIn("not investment advice", markdown)
            self.assertIn("not trade recommendations", markdown)


if __name__ == "__main__":
    unittest.main()
