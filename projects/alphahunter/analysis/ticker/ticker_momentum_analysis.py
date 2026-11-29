"""Momentum analysis for ticker reports."""

from __future__ import annotations

from typing import Any


def analyze_momentum(technical: dict[str, Any]) -> dict[str, Any]:
    rsi = technical.get("rsi_14")
    macd_hist = technical.get("macd_histogram")
    roc20 = technical.get("roc_20d")
    label = "mixed"
    if rsi is not None and macd_hist is not None and roc20 is not None:
        if rsi >= 55 and macd_hist > 0 and roc20 > 0:
            label = "positive"
        elif rsi <= 45 and macd_hist < 0 and roc20 < 0:
            label = "negative"
    return {
        "status": "available" if technical.get("status") == "available" else "unavailable",
        "rsi_14": rsi,
        "macd_line": technical.get("macd_line"),
        "macd_signal": technical.get("macd_signal"),
        "macd_histogram": macd_hist,
        "roc_5d": technical.get("roc_5d"),
        "roc_20d": roc20,
        "roc_60d": technical.get("roc_60d"),
        "momentum_label": label,
    }

