import unittest

from projects.alphahunter.nightly.technical_indicators.technical_composite import compute_technical_composite
from projects.alphahunter.nightly.technical_indicators.technical_types import TechnicalSignalRecord


class TechnicalCompositeTests(unittest.TestCase):
    def test_composite_scores_positive_setup(self):
        signal = TechnicalSignalRecord(
            ticker="ABC",
            company_name="ABC Inc.",
            generated_at="2026-01-01T00:00:00Z",
            mode="shadow",
            price_history_days=160,
            price_data_freshness="fresh",
            trend_signals=["price_above_sma_50", "price_above_sma_200", "macd_positive", "macd_improving", "adx_trend_strength", "aroon_bullish"],
            momentum_signals=["momentum_healthy", "roc_positive", "ppo_positive", "williams_r_recovering"],
            volume_signals=["obv_rising", "cmf_positive", "mfi_healthy", "vpt_rising", "vwap_support"],
        )
        composite = compute_technical_composite(signal, {"composite_weights": {"trend": 35, "momentum": 25, "volume_confirmation": 25, "volatility_risk": 15}})
        self.assertGreaterEqual(composite.technical_composite_score, 80)
        self.assertEqual("Strong Technical Confirmation", composite.technical_confirmation_label)


if __name__ == "__main__":
    unittest.main()

