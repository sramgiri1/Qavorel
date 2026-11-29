import sys
import types
import unittest
from unittest.mock import patch

from projects.alphahunter.nightly.providers.yfinance_provider import YFinanceProvider


class YFinanceProviderMockedTests(unittest.TestCase):
    def test_yfinance_provider_normalizes_mocked_response(self):
        fake_module = types.SimpleNamespace(Ticker=lambda ticker: FakeTicker())
        with patch.dict(sys.modules, {"yfinance": fake_module}):
            result = YFinanceProvider({"enabled": True}, {}).get_all_data("TEST")
        self.assertTrue(result.success)
        self.assertEqual("Test Systems Inc.", result.data.company_name)
        self.assertTrue(result.data.price_history)
        self.assertEqual("yfinance", result.data.provider_sources["latest_price"]["provider"])


class FakeTicker:
    info = {
        "longName": "Test Systems Inc.",
        "sector": "Technology",
        "industry": "Data Infrastructure",
        "marketCap": 1000000000,
        "revenueGrowth": 0.2,
    }

    def history(self, period="1y", auto_adjust=False):
        return FakeHistory()


class FakeHistory:
    empty = False

    def iterrows(self):
        for idx in range(130):
            yield FakeIndex(idx), FakeRow({"Close": 10 + idx * 0.01, "Adj Close": 10 + idx * 0.01, "Volume": 1000000})


class FakeIndex:
    def __init__(self, idx):
        self.idx = idx

    def date(self):
        return f"2025-01-{(self.idx % 28) + 1:02d}"


class FakeRow(dict):
    pass


if __name__ == "__main__":
    unittest.main()

