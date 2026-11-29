"""Priority resolution for directional signal candidates."""

from __future__ import annotations

from typing import Any


PRIORITY_ORDER = [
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

SIGNAL_STRENGTH = {
    "STRONG_BUY": "high",
    "BUY": "medium",
    "WATCH": "low",
    "HOLD": "medium",
    "SELL_REVIEW": "medium",
    "SELL": "high",
    "AVOID": "high",
    "NEEDS_REVIEW": "low",
    "DATA_BLOCKED": "blocked",
}


def resolve_signal(matches: list[dict[str, Any]]) -> dict[str, Any]:
    if not matches:
        return {
            "signal": "WATCH",
            "signal_strength": "low",
            "reason": "Default watch signal because no stronger directional rule matched.",
            "supporting_fields": {},
            "positive_drivers": [],
            "negative_drivers": [],
            "manual_checks_required": ["review_report"],
            "blocking_issues": [],
        }
    by_signal = {match["signal"]: match for match in matches}
    for signal in PRIORITY_ORDER:
        if signal in by_signal:
            match = dict(by_signal[signal])
            match["signal_strength"] = SIGNAL_STRENGTH.get(signal, "low")
            return match
    match = dict(matches[-1])
    match["signal_strength"] = SIGNAL_STRENGTH.get(match.get("signal"), "low")
    return match


def count_signals(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = {signal: 0 for signal in PRIORITY_ORDER}
    for record in records:
        signal = record.get("signal")
        if signal in counts:
            counts[signal] += 1
    return counts

