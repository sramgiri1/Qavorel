"""Ready-to-enter gates for Qavorel setup-like candidates."""

from .ready_gate import (
    apply_ready_gate,
    evaluate_emerging_ready,
    evaluate_sp500_ready,
    write_ready_gate_diagnostics,
)

__all__ = [
    "apply_ready_gate",
    "evaluate_emerging_ready",
    "evaluate_sp500_ready",
    "write_ready_gate_diagnostics",
]
