import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.brain_v2 import apply_brain_v2
from projects.alphahunter.nightly.config import load_config


class BrainV2ScoreTests(unittest.TestCase):
    def test_brain_v2_score_is_between_zero_and_one_hundred_and_uses_base_score(self):
        candidates = [_candidate("TEST", 80), _candidate("MOCK", 40)]
        ranked, summary = apply_brain_v2(candidates, load_brain_config(), load_config(), {}, "2026-05-30T12:00:00Z")
        self.assertEqual(2, summary["candidates_scored"])
        for candidate in ranked:
            score = candidate["brain_v2"]["brain_v2_score"]
            self.assertGreaterEqual(score, 0)
            self.assertLessEqual(score, 100)
        self.assertGreater(ranked[0]["brain_v2"]["components"]["base_score_component"], ranked[1]["brain_v2"]["components"]["base_score_component"])

    def test_brain_v2_risk_penalty_clamps(self):
        candidate = _candidate("RISK", 90)
        candidate["confidence"] = 0.4
        candidate["signals"]["provider_quality_band"] = "low"
        candidate["signals"]["price_above_200dma"] = False
        candidate["signals"]["distance_from_52_week_high"] = -0.5
        candidate["signals"]["price_return_1m"] = 0.7
        candidate["signals"]["provider_conflicts"] = ["price conflict"]
        candidate["risk_flags"] = ["low_liquidity", "missing_fundamentals", "high_debt_to_equity", "negative_free_cash_flow"]
        ranked, _ = apply_brain_v2([candidate], load_brain_config(), load_config(), {}, "2026-05-30T12:00:00Z")
        self.assertEqual(-25, ranked[0]["brain_v2"]["risk_penalty_component"])


def _candidate(ticker, score):
    return {
        "ticker": ticker,
        "company_name": ticker,
        "score": score,
        "confidence": 0.9,
        "signals": {
            "sector": "Technology",
            "price_above_50dma": True,
            "price_above_200dma": True,
            "distance_from_52_week_high": -0.03,
            "price_return_3m": 0.12,
            "price_return_6m": 0.20,
            "relative_volume_30d": 1.6,
            "dollar_volume_change_30d_vs_90d": 0.2,
            "average_dollar_volume_30d": 20000000,
            "provider_quality_band": "high",
        },
        "risk_flags": [],
        "missing_data": [],
        "tailwind": {"category": "datacenter", "score": 10, "strength": "strong"},
        "reasons": [],
        "score_breakdown": {"final_score": score},
        "filter_failures": [],
        "passed_filters": True,
    }


if __name__ == "__main__":
    unittest.main()
