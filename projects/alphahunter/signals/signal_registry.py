"""Registry for AlphaHunter signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_config import load_signal_definitions
from signal_types import (
    SignalCalculationContext,
    SignalDefinition,
    SignalInputBundle,
    SignalResult,
    build_error_signal,
)

from calculators import (
    acceleration_signals,
    growth_signals,
    quality_signals,
    risk_signals,
    technical_signals,
    valuation_signals,
    volume_signals,
)

SingleSignalCalculator = Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]


class SignalRegistry:
    def __init__(self, definitions: dict[str, SignalDefinition] | None = None) -> None:
        self._definitions = definitions or load_signal_definitions()
        self._signals: dict[str, SingleSignalCalculator] = {}

    @property
    def definitions(self) -> dict[str, SignalDefinition]:
        return dict(self._definitions)

    def register_signal(self, signal_name: str, calculator: SingleSignalCalculator) -> None:
        if signal_name not in self._definitions:
            raise KeyError(f"Signal definition is missing: {signal_name}")
        self._signals[signal_name] = calculator

    def get_signal(self, signal_name: str) -> SingleSignalCalculator:
        try:
            return self._signals[signal_name]
        except KeyError as exc:
            raise KeyError(f"Signal calculator is not registered: {signal_name}") from exc

    def list_signals(self) -> list[str]:
        return sorted(self._signals)

    def list_signals_by_category(self, category: str) -> list[str]:
        return sorted(
            signal_name
            for signal_name in self._signals
            if self._definitions[signal_name].signal_category == category
        )

    def run_signal(
        self,
        signal_name: str,
        input_bundle: SignalInputBundle,
        context: SignalCalculationContext,
    ) -> SignalResult:
        calculator = self.get_signal(signal_name)
        try:
            return calculator(input_bundle, context)
        except Exception as exc:  # pragma: no cover - defensive path for structured output.
            definition = self._definitions[signal_name]
            return build_error_signal(
                bundle=input_bundle,
                context=context,
                signal_name=signal_name,
                category=definition.signal_category,
                unit=definition.unit,
                formula=definition.formula,
                input_fields=definition.required_inputs,
                missing_inputs=definition.required_inputs,
                message=f"Signal calculator raised an unexpected error: {exc}",
            )

    def run_all(
        self,
        input_bundle: SignalInputBundle,
        context: SignalCalculationContext,
    ) -> list[SignalResult]:
        return [
            self.run_signal(signal_name, input_bundle, context)
            for signal_name in self.list_signals()
        ]


def build_default_signal_registry() -> SignalRegistry:
    registry = SignalRegistry()
    for module in [
        growth_signals,
        acceleration_signals,
        technical_signals,
        volume_signals,
        valuation_signals,
        quality_signals,
        risk_signals,
    ]:
        for signal_name, calculator in module.CALCULATORS.items():
            registry.register_signal(signal_name, calculator)
    return registry

