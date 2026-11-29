"""Signal distribution analysis for calibration v2."""

from __future__ import annotations

from typing import Any

from .calibration_types import SignalDistributionSummary

SIGNAL_ORDER = [
    "DATA_BLOCKED",
    "AVOID",
    "SELL",
    "SELL_REVIEW",
    "NEEDS_REVIEW",
    "STRONG_BUY",
    "BUY",
    "HOLD",
    "WATCH",
]


def analyze_distribution(records: list[dict[str, Any]], config: dict[str, Any]) -> SignalDistributionSummary:
    total = len(records)
    counts = {signal: 0 for signal in SIGNAL_ORDER}
    for record in records:
        signal = str(record.get("calibrated_signal") or record.get("signal") or "WATCH")
        counts[signal] = counts.get(signal, 0) + 1
    ratios = {signal: (count / total if total else 0.0) for signal, count in counts.items()}
    warning_config = config.get("distribution_warnings", {})
    warnings: list[str] = []
    notes: list[str] = []
    if ratios.get("NEEDS_REVIEW", 0.0) > warning_config.get("needs_review_warning_ratio", 0.70):
        warnings.append("needs_review_dominates")
        notes.append("NEEDS_REVIEW exceeds configured warning ratio.")
    if ratios.get("AVOID", 0.0) > warning_config.get("avoid_warning_ratio", 0.30):
        warnings.append("avoid_dominates")
    if ratios.get("DATA_BLOCKED", 0.0) > warning_config.get("data_blocked_warning_ratio", 0.10):
        warnings.append("data_blocked_elevated")
    if ratios.get("STRONG_BUY", 0.0) + ratios.get("BUY", 0.0) > warning_config.get("buy_warning_ratio", 0.40):
        warnings.append("positive_signals_high")
    if total and counts.get("WATCH", 0) == 0 and counts.get("NEEDS_REVIEW", 0) > total * 0.50:
        warnings.append("signal_model_too_conservative")
        notes.append("No WATCH candidates were produced while review signals dominate.")
    return SignalDistributionSummary(
        counts=counts,
        ratios={key: round(value, 4) for key, value in ratios.items()},
        healthy_distribution=not warnings,
        warning_flags=warnings,
        distribution_notes=notes,
    )
