import unittest

from projects.alphahunter.ops.retry_manager import run_with_retry


class RetryManagerTests(unittest.TestCase):
    def test_retry_manager_retries_once(self):
        calls = {"count": 0}

        def action():
            calls["count"] += 1
            return calls["count"] > 1

        result, retry = run_with_retry(action, {"retry": {"enabled": True, "max_attempts": 2, "retry_delay_seconds": 0}}, sleep_fn=lambda _: None)
        self.assertTrue(result)
        self.assertEqual(2, retry.attempts)
        self.assertTrue(retry.recovered)

    def test_retry_manager_does_not_retry_infinitely(self):
        calls = {"count": 0}

        def action():
            calls["count"] += 1
            return False

        _, retry = run_with_retry(action, {"retry": {"enabled": True, "max_attempts": 2, "retry_delay_seconds": 0}}, sleep_fn=lambda _: None)
        self.assertEqual(2, calls["count"])
        self.assertEqual("failed", retry.status)


if __name__ == "__main__":
    unittest.main()
