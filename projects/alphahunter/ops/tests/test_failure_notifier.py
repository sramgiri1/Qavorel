import unittest

from projects.alphahunter.ops.failure_notifier import build_failure_email


class FailureNotifierTests(unittest.TestCase):
    def test_failure_notifier_builds_email_without_secrets(self):
        subject, body = build_failure_email("scanner", "timeout", "health.md", "automation.json", "recent log")
        self.assertIn("Qavorel Failure", subject)
        self.assertIn("timeout", body)
        self.assertNotIn("secret", body.lower())


if __name__ == "__main__":
    unittest.main()
