"""Hard eligibility gates for Core watchlist and emerging-universe membership."""

from __future__ import annotations

from typing import Any

CORE_DEFAULTS = {
    "minimum_price": 20.0,
    "minimum_market_cap": 10_000_000_000.0,
    "minimum_price_history_days": 756,
    "minimum_median_dollar_volume_63d": 250_000_000.0,
    "minimum_median_dollar_volume_252d": 150_000_000.0,
    "minimum_average_daily_volume_63d": 1_500_000.0,
}

EMERGING_DEFAULTS = {
    "minimum_price": 3.0,
    "minimum_market_cap": 500_000_000.0,
    "minimum_price_history_days": 60,
    "minimum_average_dollar_volume_20d": 10_000_000.0,
}


def evaluate_core_eligibility(
    *,
    latest_price: float | None,
    market_cap: float | None,
    price_history_days: int,
    median_dollar_volume_63d: float | None,
    median_dollar_volume_252d: float | None,
    average_volume_63d: float | None,
    market_data_present: bool,
    config: dict[str, Any] | None = None,
) -> list[str]:
    eligibility = _eligibility_block(config)
    reasons: list[str] = []
    if not market_data_present:
        reasons.append("missing_market_data")
        return reasons
    min_price = _number(eligibility.get("minimum_price"), CORE_DEFAULTS["minimum_price"])
    min_cap = _number(eligibility.get("minimum_market_cap"), CORE_DEFAULTS["minimum_market_cap"])
    min_history = int(_number(eligibility.get("minimum_price_history_days"), CORE_DEFAULTS["minimum_price_history_days"]) or 0)
    min_dv63 = _number(eligibility.get("minimum_median_dollar_volume_63d"), CORE_DEFAULTS["minimum_median_dollar_volume_63d"])
    min_dv252 = _number(eligibility.get("minimum_median_dollar_volume_252d"), CORE_DEFAULTS["minimum_median_dollar_volume_252d"])
    min_adv = _number(eligibility.get("minimum_average_daily_volume_63d"), CORE_DEFAULTS["minimum_average_daily_volume_63d"])
    if latest_price is None:
        reasons.append("missing_price")
    elif latest_price < float(min_price or 0):
        reasons.append("price_below_minimum")
    require_market_cap = bool(eligibility.get("require_market_cap", False))
    if market_cap is None:
        if require_market_cap:
            reasons.append("missing_market_cap")
    elif market_cap < float(min_cap or 0):
        reasons.append("market_cap_below_minimum")
    if price_history_days < min_history:
        reasons.append("insufficient_price_history")
    if median_dollar_volume_63d is None:
        reasons.append("missing_median_dollar_volume_63d")
    elif median_dollar_volume_63d < float(min_dv63 or 0):
        reasons.append("median_dollar_volume_63d_below_minimum")
    if median_dollar_volume_252d is not None and min_dv252 and median_dollar_volume_252d < float(min_dv252):
        reasons.append("median_dollar_volume_252d_below_minimum")
    if average_volume_63d is not None and min_adv and average_volume_63d < float(min_adv):
        reasons.append("average_daily_volume_63d_below_minimum")
    return reasons


def evaluate_emerging_eligibility(
    *,
    latest_price: float | None,
    market_cap: float | None,
    price_history_days: int,
    average_dollar_volume_20d: float | None,
    market_data_present: bool,
    config: dict[str, Any] | None = None,
) -> list[str]:
    universe = {}
    if isinstance(config, dict):
        universe = config.get("universe", config.get("eligibility", {}))
        if not isinstance(universe, dict):
            universe = {}
    reasons: list[str] = []
    if not market_data_present:
        reasons.append("missing_market_data")
        return reasons
    min_price = _number(universe.get("minimum_price"), EMERGING_DEFAULTS["minimum_price"])
    min_cap = _number(universe.get("minimum_market_cap"), EMERGING_DEFAULTS["minimum_market_cap"])
    min_history = int(_number(universe.get("minimum_price_history_days"), EMERGING_DEFAULTS["minimum_price_history_days"]) or 0)
    min_dv = _number(universe.get("minimum_average_dollar_volume_20d"), EMERGING_DEFAULTS["minimum_average_dollar_volume_20d"])
    if latest_price is None:
        reasons.append("missing_price")
    elif latest_price < float(min_price or 0):
        reasons.append("price_below_minimum")
    if market_cap is not None and min_cap and market_cap < float(min_cap):
        reasons.append("market_cap_below_minimum")
    if price_history_days < min_history:
        reasons.append("insufficient_price_history")
    if average_dollar_volume_20d is None:
        reasons.append("missing_average_dollar_volume_20d")
    elif min_dv and average_dollar_volume_20d < float(min_dv):
        reasons.append("average_dollar_volume_20d_below_minimum")
    return reasons


def average_dollar_volume(price_history: list[dict[str, Any]], days: int = 20) -> float | None:
    rows = [row for row in price_history if isinstance(row, dict)]
    if len(rows) < min(days, 5):
        return None
    window = rows[-days:]
    values: list[float] = []
    for row in window:
        close = _number(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"), None)
        volume = _number(row.get("volume"), None)
        if close is None or volume is None:
            continue
        values.append(close * volume)
    if not values:
        return None
    return sum(values) / len(values)


def _eligibility_block(config: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(config, dict):
        return dict(CORE_DEFAULTS)
    block = config.get("eligibility", {})
    return block if isinstance(block, dict) else dict(CORE_DEFAULTS)


def _number(value: Any, default: float | None) -> float | None:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default
