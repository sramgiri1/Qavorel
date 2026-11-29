import unittest

from projects.alphahunter.nightly.technical_indicators.technical_signal_mapper import map_technical_signals
from projects.alphahunter.nightly.technical_indicators.technical_types import OHLCVBundle, OHLCVRecord


class TechnicalSignalMapperTests(unittest.TestCase):
    def test_maps_core_signals_and_risks(self):
        ohlcv = OHLCVBundle(
            ticker="ABC",
            price_history_days=160,
            dataframe_ready=True,
            records=[OHLCVRecord(date="2026-01-01", open=100, high=105, low=95, close=104, volume=1000)],
        )
        indicators = [
            _i("trend", "sma_50", 100), _i("trend", "sma_200", 90), _i("trend", "macd", 1), _i("trend", "macd_diff", 1, five=0.5), _i("trend", "adx", 26),
            _i("momentum", "rsi", 82), _i("momentum", "roc", 3), _i("momentum", "ppo", 2),
            _i("volume", "obv", 100, five=10), _i("volume", "cmf", 0.1), _i("volume", "mfi", 55),
            _i("volatility", "bollinger_high", 103),
        ]
        signal = map_technical_signals("ABC", "ABC Inc.", "shadow", ohlcv, indicators, {"signal_mapping": {}})
        self.assertIn("macd_positive", signal.trend_signals)
        self.assertIn("adx_trend_strength", signal.trend_signals)
        self.assertIn("momentum_overextended", signal.momentum_signals)
        self.assertIn("obv_rising", signal.volume_signals)
        self.assertIn("technical_overextension_risk", signal.technical_risks)


def _i(group, name, latest, five=None):
    return {"ticker": "ABC", "indicator_group": group, "indicator_name": name, "latest_value": latest, "five_day_change": five}


if __name__ == "__main__":
    unittest.main()

