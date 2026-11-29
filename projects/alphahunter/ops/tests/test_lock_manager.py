import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from projects.alphahunter.ops.lock_manager import acquire_lock, clear_stale_lock, release_lock

from ops_test_helpers import make_ops_config


class LockManagerTests(unittest.TestCase):
    def test_lock_manager_acquires_and_releases_lock(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            status = acquire_lock(config, command="test")
            self.assertTrue(status.acquired)
            released = release_lock(config, status)
        self.assertEqual("released", released.status)

    def test_lock_manager_rejects_active_lock(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            acquire_lock(config, command="test")
            status = acquire_lock(config, command="test")
            release_lock(config)
        self.assertEqual("already_running", status.status)

    def test_lock_manager_clears_stale_lock(self):
        with tempfile.TemporaryDirectory() as tempdir:
            config = make_ops_config(tempdir)
            lock_path = config["lock"]["lock_file"]
            old = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            with open(lock_path, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "started_at": old}, handle)
            status = clear_stale_lock(config)
        self.assertEqual("cleared", status.status)


if __name__ == "__main__":
    unittest.main()
