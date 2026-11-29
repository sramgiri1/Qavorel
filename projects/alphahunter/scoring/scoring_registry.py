"""Registry for Alpha Score v1 component calculators."""

from __future__ import annotations

from scoring_config import load_component_definitions
from scoring_types import ComponentScore, ScoreComponentCalculator, ScoreInputBundle, ScoringContext

from components import (
    acceleration_score,
    growth_score,
    industry_tailwind_score,
    profitability_score,
    risk_penalty,
    technical_momentum_score,
    valuation_reasonableness_score,
    volume_accumulation_score,
)


class ScoringRegistry:
    def __init__(self) -> None:
        self.component_definitions = load_component_definitions()
        self._components: dict[str, ScoreComponentCalculator] = {}

    def register_component(self, component_name: str, calculator: ScoreComponentCalculator) -> None:
        if component_name not in self.component_definitions:
            raise KeyError(f"Component definition is missing: {component_name}")
        self._components[component_name] = calculator

    def get_component(self, component_name: str) -> ScoreComponentCalculator:
        try:
            return self._components[component_name]
        except KeyError as exc:
            raise KeyError(f"Score component is not registered: {component_name}") from exc

    def list_components(self) -> list[str]:
        return sorted(self._components)

    def run_component(
        self,
        component_name: str,
        input_bundle: ScoreInputBundle,
        context: ScoringContext,
    ) -> ComponentScore:
        return self.get_component(component_name)(input_bundle, context)

    def run_all_components(
        self,
        input_bundle: ScoreInputBundle,
        context: ScoringContext,
    ) -> list[ComponentScore]:
        ordered = [
            "growth",
            "acceleration",
            "profitability",
            "technical_momentum",
            "volume_accumulation",
            "valuation_reasonableness",
            "industry_tailwind",
            "risk_penalty",
        ]
        return [self.run_component(name, input_bundle, context) for name in ordered]


def build_default_scoring_registry() -> ScoringRegistry:
    registry = ScoringRegistry()
    registry.register_component("growth", growth_score.calculate)
    registry.register_component("acceleration", acceleration_score.calculate)
    registry.register_component("profitability", profitability_score.calculate)
    registry.register_component("technical_momentum", technical_momentum_score.calculate)
    registry.register_component("volume_accumulation", volume_accumulation_score.calculate)
    registry.register_component("valuation_reasonableness", valuation_reasonableness_score.calculate)
    registry.register_component("industry_tailwind", industry_tailwind_score.calculate)
    registry.register_component("risk_penalty", risk_penalty.calculate)
    return registry

