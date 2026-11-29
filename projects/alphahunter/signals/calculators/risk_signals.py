"""Raw risk flag signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import percent_change, safe_divide, same_quarter_prior_year
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import error_signal, latest_quarter, metric, ordered_prices, period_from_record, success_signal


def _flag_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    value: bool,
    source_records: list[dict],
    source_field: str,
    notes: list[str] | None = None,
    period_record: dict | None = None,
) -> SignalResult:
    period_start, period_end = period_from_record(period_record or latest_quarter(bundle), context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=source_records,
        entity_type="risk_inputs",
        source_field=source_field,
        period_start=period_start,
        period_end=period_end,
        notes=notes or [],
    )


def negative_revenue_growth_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    prior = same_quarter_prior_year(bundle.quarterly_fundamentals, latest) if latest else None
    growth = percent_change(metric(latest, "revenue"), metric(prior, "revenue"))
    if growth is None or latest is None or prior is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="negative_revenue_growth_flag",
            missing_inputs=["revenue_growth_yoy"],
            message="Negative revenue growth flag requires current and prior-year revenue.",
            period_record=latest,
        )
    return _flag_signal(
        bundle,
        context,
        signal_name="negative_revenue_growth_flag",
        value=growth < context.risk_thresholds["declining_revenue_yoy"],
        source_records=[latest, prior],
        source_field="revenue",
        notes=[f"revenue_growth_yoy={growth}"],
        period_record=latest,
    )


def negative_free_cash_flow_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    fcf = metric(latest, "free_cash_flow")
    if latest is None or fcf is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="negative_free_cash_flow_flag",
            missing_inputs=["free_cash_flow"],
            message="Negative free cash flow flag requires latest free cash flow.",
            period_record=latest,
        )
    return _flag_signal(
        bundle,
        context,
        signal_name="negative_free_cash_flow_flag",
        value=fcf < 0,
        source_records=[latest],
        source_field="free_cash_flow",
        notes=[f"free_cash_flow={fcf}"],
        period_record=latest,
    )


def negative_fcf_margin_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    fcf_margin = safe_divide(metric(latest, "free_cash_flow"), metric(latest, "revenue"))
    if latest is None or fcf_margin is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="negative_fcf_margin_flag",
            missing_inputs=["free_cash_flow", "revenue"],
            message="Negative FCF margin flag requires free cash flow and nonzero revenue.",
            period_record=latest,
        )
    return _flag_signal(
        bundle,
        context,
        signal_name="negative_fcf_margin_flag",
        value=fcf_margin < context.risk_thresholds["negative_fcf_margin"],
        source_records=[latest],
        source_field="free_cash_flow,revenue",
        notes=[f"free_cash_flow_margin={fcf_margin}"],
        period_record=latest,
    )


def high_debt_to_equity_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    debt_to_equity = safe_divide(metric(latest, "total_debt"), metric(latest, "shareholders_equity"))
    if latest is None or debt_to_equity is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="high_debt_to_equity_flag",
            missing_inputs=["total_debt", "shareholders_equity"],
            message="High debt-to-equity flag requires debt and nonzero equity.",
            period_record=latest,
        )
    threshold = context.risk_thresholds["high_debt_to_equity"]
    return _flag_signal(
        bundle,
        context,
        signal_name="high_debt_to_equity_flag",
        value=debt_to_equity > threshold,
        source_records=[latest],
        source_field="total_debt,shareholders_equity",
        notes=[f"debt_to_equity={debt_to_equity}", f"threshold={threshold}"],
        period_record=latest,
    )


def declining_gross_margin_yoy_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _declining_margin_flag(bundle, context, signal_name="declining_gross_margin_yoy_flag", field="gross_margin")


def declining_operating_margin_yoy_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _declining_margin_flag(bundle, context, signal_name="declining_operating_margin_yoy_flag", field="operating_margin")


def _declining_margin_flag(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    field: str,
) -> SignalResult:
    latest = latest_quarter(bundle)
    prior = same_quarter_prior_year(bundle.quarterly_fundamentals, latest) if latest else None
    latest_value = metric(latest, field)
    prior_value = metric(prior, field)
    if latest is None or prior is None or latest_value is None or prior_value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[field, f"prior_year_{field}"],
            message=f"{signal_name} requires current and prior-year {field}.",
            period_record=latest,
        )
    return _flag_signal(
        bundle,
        context,
        signal_name=signal_name,
        value=latest_value < prior_value,
        source_records=[latest, prior],
        source_field=field,
        notes=[f"latest_{field}={latest_value}", f"prior_year_{field}={prior_value}"],
        period_record=latest,
    )


def share_dilution_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    prior = same_quarter_prior_year(bundle.quarterly_fundamentals, latest) if latest else None
    growth = percent_change(metric(latest, "shares_outstanding_diluted"), metric(prior, "shares_outstanding_diluted"))
    if latest is None or prior is None or growth is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="share_dilution_flag",
            missing_inputs=["current_and_prior_year_diluted_share_count"],
            message="Share dilution flag requires current and prior-year diluted shares.",
            period_record=latest,
        )
    threshold = context.risk_thresholds["share_dilution_warning_threshold"]
    return _flag_signal(
        bundle,
        context,
        signal_name="share_dilution_flag",
        value=growth > threshold,
        source_records=[latest, prior],
        source_field="shares_outstanding_diluted",
        notes=[f"share_count_growth_yoy={growth}", f"threshold={threshold}"],
        period_record=latest,
    )


def insufficient_price_history_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    prices = ordered_prices(bundle)
    required_days = context.price_lookbacks["week_52_days"]
    source_records = prices[:1] + prices[-1:] if prices else []
    return _flag_signal(
        bundle,
        context,
        signal_name="insufficient_price_history_flag",
        value=len(prices) < required_days,
        source_records=source_records,
        source_field="daily_price.date",
        notes=[f"price_history_days={len(prices)}", f"required_days={required_days}"],
    )


def missing_fundamentals_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    source_records = [record for record in [bundle.company, bundle.security] if isinstance(record, dict)]
    return _flag_signal(
        bundle,
        context,
        signal_name="missing_fundamentals_flag",
        value=not bundle.quarterly_fundamentals,
        source_records=source_records,
        source_field="quarterly_fundamentals",
        notes=[f"quarterly_fundamentals_count={len(bundle.quarterly_fundamentals)}"],
    )


def stale_data_flag(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    records = []
    if bundle.company:
        records.append(bundle.company)
    if bundle.security:
        records.append(bundle.security)
    records.extend(bundle.quarterly_fundamentals[:1])
    records.extend(bundle.daily_prices[-1:])
    stale_records = [
        record.get("id", "unknown")
        for record in records
        if isinstance(record.get("data_quality"), dict) and record["data_quality"].get("stale")
    ]
    return _flag_signal(
        bundle,
        context,
        signal_name="stale_data_flag",
        value=bool(stale_records),
        source_records=records,
        source_field="data_quality.stale",
        notes=[f"stale_record_ids={stale_records}"],
    )


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "negative_revenue_growth_flag": negative_revenue_growth_flag,
    "negative_free_cash_flow_flag": negative_free_cash_flow_flag,
    "negative_fcf_margin_flag": negative_fcf_margin_flag,
    "high_debt_to_equity_flag": high_debt_to_equity_flag,
    "declining_gross_margin_yoy_flag": declining_gross_margin_yoy_flag,
    "declining_operating_margin_yoy_flag": declining_operating_margin_yoy_flag,
    "share_dilution_flag": share_dilution_flag,
    "insufficient_price_history_flag": insufficient_price_history_flag,
    "missing_fundamentals_flag": missing_fundamentals_flag,
    "stale_data_flag": stale_data_flag,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]

