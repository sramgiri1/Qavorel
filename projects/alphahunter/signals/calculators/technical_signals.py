"""Technical signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import percent_change, safe_divide, simple_average, simple_moving_average
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import adjusted_price, error_signal, ordered_prices, price_period, success_signal


def _close_values(prices: list[dict]) -> tuple[list[float], list[str]]:
    values: list[float] = []
    used_close_fallback = False
    for record in prices:
        value = adjusted_price(record)
        if value is not None:
            values.append(value)
            if record.get("adjusted_close", {}).get("normalized_value") is None:
                used_close_fallback = True
    notes = ["Fallback to close used where adjusted_close was unavailable."] if used_close_fallback else []
    return values, notes


def _source_records(prices: list[dict], window: int | None = None) -> list[dict]:
    if window is None:
        return prices
    return prices[-window:]


def _moving_average_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    window: int,
) -> SignalResult:
    prices = ordered_prices(bundle)
    values, notes = _close_values(prices)
    value = simple_moving_average(values, window)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes,
    )


def simple_moving_average_50d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _moving_average_signal(
        bundle,
        context,
        signal_name="simple_moving_average_50d",
        window=context.price_lookbacks["short_ma_days"],
    )


def simple_moving_average_200d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _moving_average_signal(
        bundle,
        context,
        signal_name="simple_moving_average_200d",
        window=context.price_lookbacks["long_ma_days"],
    )


def _price_above_ma_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    window: int,
) -> SignalResult:
    prices = ordered_prices(bundle)
    values, notes = _close_values(prices)
    if not prices or len(values) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    latest = values[-1]
    moving_average = simple_average(values[-window:])
    if moving_average is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["valid_adjusted_close_values"],
            message="Moving average could not be calculated.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=latest > moving_average,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"latest_adjusted_close={latest}", f"moving_average={moving_average}"],
    )


def price_above_50dma(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _price_above_ma_signal(
        bundle,
        context,
        signal_name="price_above_50dma",
        window=context.price_lookbacks["short_ma_days"],
    )


def price_above_200dma(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _price_above_ma_signal(
        bundle,
        context,
        signal_name="price_above_200dma",
        window=context.price_lookbacks["long_ma_days"],
    )


def distance_from_52_week_high(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    prices = ordered_prices(bundle)
    values, notes = _close_values(prices)
    window = context.price_lookbacks["week_52_days"]
    if len(values) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="distance_from_52_week_high",
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    lookback = values[-window:]
    high = max(lookback)
    value = safe_divide(values[-1] - high, high)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="distance_from_52_week_high",
            missing_inputs=["nonzero_52_week_high"],
            message="52-week high is missing or zero.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="distance_from_52_week_high",
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"highest_adjusted_close={high}"],
    )


def distance_from_52_week_low(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    prices = ordered_prices(bundle)
    values, notes = _close_values(prices)
    window = context.price_lookbacks["week_52_days"]
    if len(values) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="distance_from_52_week_low",
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    lookback = values[-window:]
    low = min(lookback)
    value = safe_divide(values[-1] - low, low)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="distance_from_52_week_low",
            missing_inputs=["nonzero_52_week_low"],
            message="52-week low is missing or zero.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="distance_from_52_week_low",
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"lowest_adjusted_close={low}"],
    )


def _return_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    days: int,
) -> SignalResult:
    prices = ordered_prices(bundle)
    values, notes = _close_values(prices)
    if len(values) <= days:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{days + 1}_price_records"],
            message=f"At least {days + 1} price records are required.",
        )
    value = percent_change(values[-1], values[-1 - days])
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["valid_adjusted_close_values"],
            message="Return could not be calculated from available prices.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=[prices[-1 - days], prices[-1]],
        entity_type="daily_price",
        source_field="adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"lookback_trading_days={days}"],
    )


def percent_return_1m(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _return_signal(bundle, context, signal_name="percent_return_1m", days=21)


def percent_return_3m(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _return_signal(bundle, context, signal_name="percent_return_3m", days=63)


def percent_return_6m(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _return_signal(bundle, context, signal_name="percent_return_6m", days=126)


def percent_return_12m(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _return_signal(bundle, context, signal_name="percent_return_12m", days=252)


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "simple_moving_average_50d": simple_moving_average_50d,
    "simple_moving_average_200d": simple_moving_average_200d,
    "price_above_50dma": price_above_50dma,
    "price_above_200dma": price_above_200dma,
    "distance_from_52_week_high": distance_from_52_week_high,
    "distance_from_52_week_low": distance_from_52_week_low,
    "percent_return_1m": percent_return_1m,
    "percent_return_3m": percent_return_3m,
    "percent_return_6m": percent_return_6m,
    "percent_return_12m": percent_return_12m,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]
