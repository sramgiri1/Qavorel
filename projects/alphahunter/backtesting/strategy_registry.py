"""Strategy registry for AlphaHunter backtests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backtest_config import DEFAULT_STRATEGY_DEFINITIONS_PATH, load_strategy_definitions
from strategies.component_leader_strategy import ComponentLeaderStrategy
from strategies.score_threshold_strategy import ScoreThresholdStrategy
from strategies.top_acceleration_score_strategy import TopAccelerationScoreStrategy
from strategies.top_alpha_score_strategy import TopAlphaScoreStrategy
from strategies.top_growth_score_strategy import TopGrowthScoreStrategy
from strategies.top_low_risk_alpha_strategy import TopLowRiskAlphaStrategy
from strategies.top_momentum_score_strategy import TopMomentumScoreStrategy


class StrategyRegistry:
    def __init__(self, definitions: dict[str, Any] | None = None) -> None:
        self.definitions = definitions or load_strategy_definitions()
        self._strategies: dict[str, Any] = {}

    def register_strategy(self, strategy_name: str, strategy_instance: Any) -> None:
        self._strategies[strategy_name] = strategy_instance

    def get_strategy(self, strategy_name: str) -> Any:
        return self._strategies[strategy_name]

    def list_strategies(self) -> list[str]:
        return sorted(self._strategies)

    def run_strategy(
        self,
        strategy_name: str,
        available_scores: list[dict[str, Any]],
        available_signals: list[dict[str, Any]],
        available_universe: list[dict[str, Any]],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        strategy = self.get_strategy(strategy_name)
        definition = self.definitions.get(strategy_name, {})
        strategy_context = {**context, "definition": definition}
        return strategy.select(available_scores, available_signals, available_universe, strategy_context)


def build_default_strategy_registry(definitions_path: str | Path = DEFAULT_STRATEGY_DEFINITIONS_PATH) -> StrategyRegistry:
    registry = StrategyRegistry(load_strategy_definitions(definitions_path))
    registry.register_strategy("top_alpha_score", TopAlphaScoreStrategy())
    registry.register_strategy("top_growth_score", TopGrowthScoreStrategy())
    registry.register_strategy("top_acceleration_score", TopAccelerationScoreStrategy())
    registry.register_strategy("top_momentum_score", TopMomentumScoreStrategy())
    registry.register_strategy("low_risk_alpha", TopLowRiskAlphaStrategy())
    registry.register_strategy("score_threshold", ScoreThresholdStrategy())
    registry.register_strategy("component_leader", ComponentLeaderStrategy())
    return registry


def load_strategy_definitions_from_config(config_path: str | Path = DEFAULT_STRATEGY_DEFINITIONS_PATH) -> dict[str, Any]:
    return load_strategy_definitions(config_path)
