import unittest

from projects.alphahunter.nightly.backtest.backtest_config import load_backtest_config
from projects.alphahunter.nightly.backtest.strategy_rules import apply_strategy, strategy_definitions


class StrategyRulesTests(unittest.TestCase):
    def test_strategy_rules_select_expected_candidates(self):
        config = load_backtest_config()
        candidates = [
            {"ticker": "AAA", "brain_v2_score": 90, "confidence": 0.8, "data_quality": 0.9, "risk_flags": [], "quality_status": "reasonable_candidate", "breakout_flag": True, "new_entrant_flag": True, "price_above_200dma": True},
            {"ticker": "BBB", "brain_v2_score": 85, "confidence": 0.5, "data_quality": 0.4, "risk_flags": ["high_debt"], "quality_status": "high_risk", "breakout_flag": False, "new_entrant_flag": False, "price_above_200dma": False},
        ]
        definitions = {definition.strategy_name: definition for definition in strategy_definitions(config)}
        self.assertEqual(["AAA", "BBB"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_brain_v2"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_confidence_filtered"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_excluding_high_risk"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_excluding_low_data_quality"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_breakout_candidates"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["top_10_new_entrants"], config)[0]])
        self.assertEqual(["AAA"], [item["ticker"] for item in apply_strategy(candidates, definitions["price_above_200dma_filter"], config)[0]])


if __name__ == "__main__":
    unittest.main()
