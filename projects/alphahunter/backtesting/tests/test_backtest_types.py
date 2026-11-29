import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtest_types import BiasCheckResult, TradeRecord


class BacktestTypesTests(unittest.TestCase):
    def test_dataclasses_convert_to_dict(self):
        result = BiasCheckResult("lookahead_bias", "passed", "info", "ok")
        self.assertEqual("lookahead_bias", result.to_dict()["check_name"])

    def test_trade_record_fields_exist(self):
        trade = TradeRecord("2023-01-31", "TEST", 10, 20, 1, "open", 200)
        self.assertEqual("TEST", trade.ticker)
        self.assertEqual("open", trade.action)


if __name__ == "__main__":
    unittest.main()
