import sys
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.automation.command_runner import run_command


class CommandRunnerTests(unittest.TestCase):
    def test_command_runner_captures_success(self):
        result = run_command(f"{sys.executable} -c \"print('ok')\"", timeout_seconds=5)
        self.assertTrue(result["success"])
        self.assertEqual(0, result["exit_code"])
        self.assertIn("ok", result["stdout"])

    def test_command_runner_resolves_default_python_command(self):
        result = run_command("python -c \"print('ok')\"", timeout_seconds=5)
        self.assertTrue(result["success"])
        self.assertEqual(0, result["exit_code"])
        self.assertIn("ok", result["stdout"])

    def test_command_runner_resolves_python3_to_current_interpreter(self):
        result = run_command("python3 -c \"import sys; print(sys.executable)\"", timeout_seconds=5)
        self.assertTrue(result["success"])
        self.assertIn(sys.executable, result["stdout"])

    def test_command_runner_captures_failure(self):
        result = run_command(f"{sys.executable} -c \"import sys; sys.exit(2)\"", timeout_seconds=5)
        self.assertFalse(result["success"])
        self.assertEqual(2, result["exit_code"])

    def test_command_runner_handles_timeout(self):
        result = run_command(f"{sys.executable} -c \"import time; time.sleep(2)\"", timeout_seconds=1)
        self.assertFalse(result["success"])
        self.assertIn("timed out", result["error_message"])

    def test_command_runner_writes_heartbeat(self):
        with tempfile.TemporaryDirectory() as tempdir:
            heartbeat = Path(tempdir) / "heartbeat.json"
            result = run_command(f"{sys.executable} -c \"print('ok')\"", timeout_seconds=5, heartbeat_path=heartbeat)
            text = heartbeat.read_text(encoding="utf-8")
        self.assertTrue(result["success"])
        self.assertIn('"status": "completed"', text)

    def test_command_runner_kills_stale_child_heartbeat(self):
        with tempfile.TemporaryDirectory() as tempdir:
            child = Path(tempdir) / "child.json"
            code = (
                "import pathlib,time;"
                f"pathlib.Path({str(child)!r}).write_text('{{\"heartbeat_at\":\"2026-01-01T00:00:00Z\",\"current_stage\":\"provider_fetch\"}}');"
                "time.sleep(5)"
            )
            script = Path(tempdir) / "stale_child.py"
            script.write_text(code, encoding="utf-8")
            result = run_command(
                f"{sys.executable} {script}",
                timeout_seconds=10,
                child_heartbeat_path=child,
                heartbeat_stale_seconds=1,
                kill_after_stale_seconds=1,
            )
        self.assertFalse(result["success"])
        self.assertIn("heartbeat stale", result["error_message"])


if __name__ == "__main__":
    unittest.main()
