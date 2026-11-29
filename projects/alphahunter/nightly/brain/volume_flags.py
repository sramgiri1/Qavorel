"""Volume confirmation flags for Brain v2."""

from __future__ import annotations

from typing import Any


def detect_volume_flags(candidate: dict[str, Any], min_avg_dollar_volume: float) -> dict[str, bool]:
    signals = candidate.get("signals", {})
    rel_volume = signals.get("relative_volume_30d")
    dollar_change = signals.get("dollar_volume_change_30d_vs_90d")
    avg_dollar = signals.get("average_dollar_volume_30d")
    rel = rel_volume if isinstance(rel_volume, (int, float)) else 0
    avg = avg_dollar if isinstance(avg_dollar, (int, float)) else 0
    return {
        "relative_volume_elevated": rel >= 1.2,
        "relative_volume_high": rel >= 1.5,
        "relative_volume_extreme": rel >= 2.0,
        "dollar_volume_expanding": isinstance(dollar_change, (int, float)) and dollar_change > 0,
        "liquidity_ok": avg >= min_avg_dollar_volume,
        "liquidity_warning": avg < min_avg_dollar_volume,
    }

