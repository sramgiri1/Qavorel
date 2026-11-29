import unittest

from projects.alphahunter.ops.ops_types import LockStatus, OpsRunResult, StepStatus


class OpsTypesTests(unittest.TestCase):
    def test_ops_types_serialize(self):
        self.assertEqual("acquired", LockStatus(status="acquired", lock_file="x").to_dict()["status"])
        self.assertEqual("scanner", StepStatus(step_name="scanner", status="healthy").to_dict()["step_name"])
        result = OpsRunResult("now", "healthy", "success", "success", "healthy", "healthy", "healthy", "healthy", "released", "not_run")
        self.assertEqual("healthy", result.to_dict()["overall_status"])


if __name__ == "__main__":
    unittest.main()
