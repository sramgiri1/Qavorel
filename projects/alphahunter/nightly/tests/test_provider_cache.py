import json
import tempfile
import time
import unittest
from pathlib import Path

from projects.alphahunter.nightly.providers.cache import ProviderCache


class ProviderCacheTests(unittest.TestCase):
    def test_provider_cache_writes_reads_and_expires_json(self):
        with tempfile.TemporaryDirectory() as tempdir:
            cache = ProviderCache({"enabled": True, "cache_dir": tempdir})
            cache.set("fmp", "TEST", "profile", {"value": 1})
            self.assertEqual({"value": 1}, cache.get("fmp", "TEST", "profile", ttl_seconds=60))
            self.assertIsNone(cache.get("fmp", "TEST", "profile", ttl_seconds=0))

    def test_provider_cache_tolerates_corrupt_file(self):
        with tempfile.TemporaryDirectory() as tempdir:
            cache = ProviderCache({"enabled": True, "cache_dir": tempdir})
            path = cache.path_for("fmp", "TEST", "profile")
            path.write_text("{bad json", encoding="utf-8")
            self.assertIsNone(cache.get("fmp", "TEST", "profile", ttl_seconds=60))


if __name__ == "__main__":
    unittest.main()

