import unittest

from projects.alphahunter.nightly.providers.fmp_mapper import map_fmp_payload


class FMPMapperTests(unittest.TestCase):
    def test_fmp_mapper_maps_profile_quote_history_and_fundamentals(self):
        data = map_fmp_payload("TEST", _payload())
        self.assertEqual("Test Systems Inc.", data.company_name)
        self.assertEqual("Technology", data.sector)
        self.assertEqual(10.5, data.latest_price)
        self.assertEqual(1000000000, data.market_cap)
        self.assertTrue(data.price_history)
        self.assertAlmostEqual(0.2, data.revenue_growth)
        self.assertEqual(80, data.free_cash_flow)
        self.assertAlmostEqual(0.5, data.gross_margin)
        self.assertAlmostEqual(0.25, data.operating_margin)
        self.assertAlmostEqual(0.2, data.debt_to_equity)
        self.assertIn("free_cash_flow", data.formulas_used)
        self.assertEqual("fmp", data.field_sources["market_cap"]["provider"])

    def test_fmp_mapper_handles_division_by_zero(self):
        payload = _payload()
        payload["income_statement"][0]["revenue"] = 0
        payload["balance_sheet"][0]["totalStockholdersEquity"] = 0
        data = map_fmp_payload("TEST", payload)
        self.assertIsNone(data.gross_margin)
        self.assertIsNone(data.debt_to_equity)
        self.assertIn("gross_margin", data.missing_fields)


def _payload():
    return {
        "profile": [{
            "companyName": "Test Systems Inc.",
            "sector": "Technology",
            "industry": "Infrastructure Software",
            "description": "Cloud infrastructure",
            "exchangeShortName": "NASDAQ",
            "country": "US",
            "currency": "USD",
            "mktCap": 1000000000,
        }],
        "quote": [{"price": 10.5, "avgVolume": 1000000, "sharesOutstanding": 100000000}],
        "historical_prices": {"historical": [{"date": "2026-05-29", "close": 10.5, "adjClose": 10.4, "volume": 1000000}]},
        "income_statement": [
            {"revenue": 120, "grossProfit": 60, "operatingIncome": 30, "netIncome": 18, "eps": 1.2},
            {"revenue": 110, "grossProfit": 55, "operatingIncome": 25, "netIncome": 15, "eps": 1.1},
            {"revenue": 105, "grossProfit": 52, "operatingIncome": 24, "netIncome": 13, "eps": 1.0},
            {"revenue": 100, "grossProfit": 50, "operatingIncome": 22, "netIncome": 12, "eps": 0.9},
            {"revenue": 100, "grossProfit": 50, "operatingIncome": 20, "netIncome": 10, "eps": 0.8},
        ],
        "cash_flow_statement": [{"operatingCashFlow": 100, "capitalExpenditure": 20}],
        "balance_sheet": [{"totalDebt": 50, "cashAndCashEquivalents": 20, "totalStockholdersEquity": 250}],
        "key_metrics": [{}],
        "ratios": [{}],
        "earnings_calendar": [{"date": "2026-06-10"}],
        "stock_news": [{"publishedDate": "2026-05-29", "title": "Product release", "url": "https://example.test"}],
    }


if __name__ == "__main__":
    unittest.main()
