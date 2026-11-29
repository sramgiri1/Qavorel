import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import SIGNALS_DIR, bundle, cloned_bundle, context, metric_set

sys.path.insert(0, str(SIGNALS_DIR))

from calculators.risk_signals import (
    missing_fundamentals_flag,
    negative_free_cash_flow_flag,
    stale_data_flag,
)


class RiskSignalTests(unittest.TestCase):
    def test_risk_flag_triggers_correctly(self):
        input_bundle = cloned_bundle()
        latest = sorted(input_bundle.quarterly_fundamentals, key=lambda record: record["period_end"])[-1]
        metric_set(latest, "free_cash_flow", -1000)
        result = negative_free_cash_flow_flag(input_bundle, context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertTrue(result["value"]["normalized_value"])

    def test_missing_fundamentals_flag_is_raw_boolean(self):
        input_bundle = cloned_bundle()
        input_bundle.quarterly_fundamentals = []
        result = missing_fundamentals_flag(input_bundle, context()).to_dict()
        self.assertFalse(result["error_state"]["has_error"])
        self.assertTrue(result["value"]["normalized_value"])

    def test_stale_data_flag_reads_input_data_quality(self):
        input_bundle = cloned_bundle()
        input_bundle.company["data_quality"]["stale"] = True
        result = stale_data_flag(input_bundle, context()).to_dict()
        self.assertTrue(result["value"]["normalized_value"])


if __name__ == "__main__":
    unittest.main()

