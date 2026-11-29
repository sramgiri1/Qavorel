"""Volume signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import linear_slope, safe_divide, simple_average
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import adjusted_price, error_signal, metric, ordered_prices, price_period, success_signal


def _volumes(prices: list[dict]) -> list[float]:
    return [value for value in (metric(record, "volume") for record in prices) if value is not None]


def _dollar_volumes(prices: list[dict]) -> list[float]:
    values: list[float] = []
    for record in prices:
        price = adjusted_price(record)
        volume = metric(record, "volume")
        if price is not None and volume is not None:
            values.append(price * volume)
    return values


def _source_records(prices: list[dict], window: int) -> list[dict]:
    return prices[-window:]


def _average_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    window: int,
    dollar: bool = False,
) -> SignalResult:
    prices = ordered_prices(bundle)
    if len(prices) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    values = _dollar_volumes(prices[-window:]) if dollar else _volumes(prices[-window:])
    value = simple_average(values)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["valid_volume_inputs"],
            message="Average volume could not be calculated.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="adjusted_close,volume" if dollar else "volume",
        period_start=period_start,
        period_end=period_end,
        notes=[f"lookback_trading_days={window}"],
    )


def average_volume_30d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _average_signal(bundle, context, signal_name="average_volume_30d", window=context.price_lookbacks["relative_volume_days"])


def average_volume_90d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _average_signal(bundle, context, signal_name="average_volume_90d", window=context.price_lookbacks["relative_volume_long_days"])


def average_dollar_volume_30d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _average_signal(bundle, context, signal_name="average_dollar_volume_30d", window=context.price_lookbacks["relative_volume_days"], dollar=True)


def average_dollar_volume_90d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _average_signal(bundle, context, signal_name="average_dollar_volume_90d", window=context.price_lookbacks["relative_volume_long_days"], dollar=True)


def _relative_volume_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    window: int,
) -> SignalResult:
    prices = ordered_prices(bundle)
    if len(prices) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    latest_volume = metric(prices[-1], "volume")
    average_volume = simple_average(_volumes(prices[-window:]))
    value = safe_divide(latest_volume, average_volume)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["valid_volume_inputs"],
            message="Relative volume could not be calculated.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="volume",
        period_start=period_start,
        period_end=period_end,
        notes=[f"latest_volume={latest_volume}", f"average_volume={average_volume}"],
    )


def relative_volume_30d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _relative_volume_signal(bundle, context, signal_name="relative_volume_30d", window=context.price_lookbacks["relative_volume_days"])


def relative_volume_90d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _relative_volume_signal(bundle, context, signal_name="relative_volume_90d", window=context.price_lookbacks["relative_volume_long_days"])


def dollar_volume_change_30d_vs_90d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    prices = ordered_prices(bundle)
    long_window = context.price_lookbacks["relative_volume_long_days"]
    short_window = context.price_lookbacks["relative_volume_days"]
    if len(prices) < long_window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="dollar_volume_change_30d_vs_90d",
            missing_inputs=[f"{long_window}_price_records"],
            message=f"At least {long_window} price records are required.",
        )
    avg_short = simple_average(_dollar_volumes(prices[-short_window:]))
    avg_long = simple_average(_dollar_volumes(prices[-long_window:]))
    ratio = safe_divide(avg_short, avg_long)
    if ratio is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="dollar_volume_change_30d_vs_90d",
            missing_inputs=["valid_dollar_volume_inputs"],
            message="Dollar-volume change could not be calculated.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="dollar_volume_change_30d_vs_90d",
        value=ratio - 1,
        source_records=_source_records(prices, long_window),
        entity_type="daily_price",
        source_field="adjusted_close,volume",
        period_start=period_start,
        period_end=period_end,
        notes=[f"average_dollar_volume_30d={avg_short}", f"average_dollar_volume_90d={avg_long}"],
    )


def volume_trend_slope_30d(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    prices = ordered_prices(bundle)
    window = context.price_lookbacks["relative_volume_days"]
    if len(prices) < window:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="volume_trend_slope_30d",
            missing_inputs=[f"{window}_price_records"],
            message=f"At least {window} price records are required.",
        )
    value = linear_slope(_volumes(prices[-window:]))
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="volume_trend_slope_30d",
            missing_inputs=["valid_volume_inputs"],
            message="Volume slope could not be calculated.",
        )
    period_start, period_end = price_period(bundle, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="volume_trend_slope_30d",
        value=value,
        source_records=_source_records(prices, window),
        entity_type="daily_price",
        source_field="volume",
        period_start=period_start,
        period_end=period_end,
        notes=[f"lookback_trading_days={window}"],
    )


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "average_volume_30d": average_volume_30d,
    "average_volume_90d": average_volume_90d,
    "average_dollar_volume_30d": average_dollar_volume_30d,
    "average_dollar_volume_90d": average_dollar_volume_90d,
    "relative_volume_30d": relative_volume_30d,
    "relative_volume_90d": relative_volume_90d,
    "dollar_volume_change_30d_vs_90d": dollar_volume_change_30d_vs_90d,
    "volume_trend_slope_30d": volume_trend_slope_30d,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]
