import json
import tempfile
import unittest
from pathlib import Path

from projects.alphahunter.nightly.technical_indicators.technical_alignment import build_technical_directional_alignment
from projects.alphahunter.nightly.technical_indicators.technical_composite import compute_technical_composite
from projects.alphahunter.nightly.technical_indicators.technical_report import write_technical_outputs
from projects.alphahunter.nightly.technical_indicators.technical_signal_mapper import map_technical_signals
from projects.alphahunter.nightly.technical_indicators.technical_types import OHLCVBundle, OHLCVRecord, TechnicalSignalRecord


class TechnicalM18ATests(unittest.TestCase):
    def test_risks_are_deduplicated_with_evidence_count(self):
        signal = map_technical_signals("ABC", "ABC Inc.", "shadow", _ohlcv(), [
            _i("trend", "sma_50", 100),
            _i("trend", "sma_200", 90),
            _i("momentum", "rsi", 84),
            _i("momentum", "stoch_rsi", 0.95),
            _i("volume", "mfi", 85),
            _i("volatility", "bollinger_high", 103),
        ], {"signal_mapping": {}})
        self.assertEqual(1, signal.technical_risks.count("technical_overextension_risk"))
        self.assertGreaterEqual(signal.technical_risk_evidence_count["technical_overextension_risk"], 3)

    def test_strong_is_downgraded_to_positive_with_risk(self):
        composite = compute_technical_composite(_strong_signal_with_mfi_risk(), _weights())
        self.assertEqual("Positive Technical Confirmation", composite.technical_confirmation_label)
        self.assertEqual("With Risk", composite.technical_confirmation_subtype)

    def test_strong_clean_remains_when_no_risks(self):
        composite = compute_technical_composite(_clean_strong_signal(), _weights())
        self.assertEqual("Strong Technical Confirmation", composite.technical_confirmation_label)
        self.assertEqual("Clean", composite.technical_confirmation_subtype)

    def test_overextension_explanation_is_specific(self):
        signal = _clean_strong_signal()
        signal.momentum_signals.extend(["rsi_value:91.9", "momentum_overextended", "stoch_rsi_value:0.98", "stoch_rsi_overextended"])
        signal.volatility_signals.extend(["bollinger_overextended", "ulcer_index_value:12.2", "ulcer_risk_elevated"])
        signal.technical_risks = ["technical_overextension_risk", "ulcer_risk_elevated"]
        signal.technical_risk_evidence_count = {"technical_overextension_risk": 2, "ulcer_risk_elevated": 1}
        composite = compute_technical_composite(signal, _weights())
        self.assertEqual("Overextended Risk", composite.technical_confirmation_label)
        self.assertIn("RSI is above 80", composite.technical_signal_summary)
        self.assertIn("Stoch RSI", composite.technical_signal_summary)
        self.assertIn("Ulcer risk", composite.technical_signal_summary)

    def test_conflict_detection(self):
        composite = compute_technical_composite(_strong_signal_with_mfi_risk(), _weights())
        self.assertIn("strong_trend_but_overextended", composite.technical_conflicts)

    def test_alignment_detects_buy_with_overextension_risk(self):
        with tempfile.TemporaryDirectory() as tempdir:
            directional = Path(tempdir) / "signals.json"
            directional.write_text(json.dumps({"signals": [{"ticker": "ABC", "signal": "BUY"}]}), encoding="utf-8")
            payload = build_technical_directional_alignment(
                [{"ticker": "ABC", "technical_confirmation_label": "Overextended Risk", "technical_confirmation_subtype": "Momentum"}],
                {"input_files": {"directional_signals_json": str(directional)}},
                "2026-01-01T00:00:00Z",
            )
            self.assertEqual("buy_with_overextended_risk", payload["alignments"][0]["alignment_category"])
            self.assertEqual(0, payload["provider_calls_made"])

    def test_alignment_detects_sell_review_with_positive_technicals(self):
        with tempfile.TemporaryDirectory() as tempdir:
            directional = Path(tempdir) / "signals.json"
            directional.write_text(json.dumps({"signals": [{"ticker": "ABC", "signal": "SELL_REVIEW"}]}), encoding="utf-8")
            payload = build_technical_directional_alignment(
                [{"ticker": "ABC", "technical_confirmation_label": "Positive Technical Confirmation", "technical_confirmation_subtype": "Clean"}],
                {"input_files": {"directional_signals_json": str(directional)}},
                "2026-01-01T00:00:00Z",
            )
            self.assertEqual("sell_review_with_positive_technicals", payload["alignments"][0]["alignment_category"])

    def test_mixed_weak_and_deterioration_can_be_produced(self):
        self.assertEqual("Mixed Technical Setup", compute_technical_composite(_mixed_signal(), _weights()).technical_confirmation_label)
        self.assertEqual("Weak Technical Setup", compute_technical_composite(_weak_signal(), _weights()).technical_confirmation_label)
        self.assertEqual("Deterioration Risk", compute_technical_composite(_deterioration_signal(), _weights()).technical_confirmation_label)

    def test_report_writes_alignment_and_history(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            directional = root / "directional.json"
            directional.write_text(json.dumps({"signals": [{"ticker": "ABC", "signal": "BUY"}]}), encoding="utf-8")
            config = {
                "input_files": {"directional_signals_json": str(directional)},
                "output": {
                    "technical_indicators_json": str(root / "indicators.json"),
                    "technical_signals_json": str(root / "signals.json"),
                    "technical_summary_json": str(root / "summary.json"),
                    "technical_report_md": str(root / "report.md"),
                    "technical_directional_alignment_json": str(root / "alignment.json"),
                    "technical_directional_alignment_md": str(root / "alignment.md"),
                    "technical_history_dir": str(root / "history"),
                },
            }
            payload = {
                "generated_at": "2026-01-01T00:00:00Z",
                "indicators": [],
                "signals": [],
                "composites": [{"ticker": "ABC", "technical_confirmation_label": "Overextended Risk"}],
                "summary": {"mode": "shadow", "provider_calls_made": 0, "fmp_calls_made": 0, "local_only_mode": True},
            }
            paths = write_technical_outputs(payload, config)
            self.assertTrue(Path(paths["technical_directional_alignment_json"]).exists())
            self.assertTrue(Path(paths["technical_history_signals_json"]).exists())
            self.assertIn("Overextended Risk Detail", Path(paths["technical_report_md"]).read_text())


def _ohlcv():
    return OHLCVBundle(
        ticker="ABC",
        price_history_days=160,
        dataframe_ready=True,
        records=[OHLCVRecord(date="2026-01-01", open=100, high=105, low=95, close=104, volume=1000)],
    )


def _i(group, name, latest, five=None):
    return {"ticker": "ABC", "indicator_group": group, "indicator_name": name, "latest_value": latest, "five_day_change": five}


def _weights():
    return {"composite_weights": {"trend": 35, "momentum": 25, "volume_confirmation": 25, "volatility_risk": 15}}


def _clean_strong_signal():
    return TechnicalSignalRecord(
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


def _strong_signal_with_mfi_risk():
    signal = _clean_strong_signal()
    signal.volume_signals = ["obv_rising", "cmf_positive", "mfi_overbought", "mfi_value:84.5", "vpt_rising", "vwap_support"]
    signal.technical_risks = ["technical_overextension_risk"]
    signal.technical_risk_evidence_count = {"technical_overextension_risk": 1}
    return signal


def _mixed_signal():
    return TechnicalSignalRecord(
        ticker="ABC",
        company_name="ABC Inc.",
        generated_at="2026-01-01T00:00:00Z",
        mode="shadow",
        price_history_days=160,
        price_data_freshness="fresh",
        trend_signals=["price_above_sma_50", "price_above_sma_200", "macd_positive"],
        momentum_signals=["roc_positive", "stoch_rsi_value:0.4"],
        volume_signals=["cmf_positive"],
    )


def _weak_signal():
    return TechnicalSignalRecord(
        ticker="ABC",
        company_name="ABC Inc.",
        generated_at="2026-01-01T00:00:00Z",
        mode="shadow",
        price_history_days=160,
        price_data_freshness="fresh",
        trend_signals=[],
        momentum_signals=[],
        volume_signals=["volume_not_confirmed"],
    )


def _deterioration_signal():
    return TechnicalSignalRecord(
        ticker="ABC",
        company_name="ABC Inc.",
        generated_at="2026-01-01T00:00:00Z",
        mode="shadow",
        price_history_days=160,
        price_data_freshness="fresh",
        trend_signals=["price_below_sma_50", "price_below_sma_200", "macd_negative"],
        momentum_signals=["momentum_weak"],
        volume_signals=["obv_falling", "cmf_negative"],
    )


if __name__ == "__main__":
    unittest.main()
