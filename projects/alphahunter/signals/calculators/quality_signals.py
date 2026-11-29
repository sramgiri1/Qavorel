"""Business quality signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import percent_change, safe_divide, same_quarter_prior_year
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import error_signal, latest_quarter, metric, period_from_record, success_signal


def _ratio_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    numerator_field: str,
    denominator_field: str,
    zero_denominator_message: str,
) -> SignalResult:
    latest = latest_quarter(bundle)
    if latest is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=["quarterly_fundamentals"],
            message="Quarterly fundamentals are required for quality calculation.",
        )
    numerator = metric(latest, numerator_field)
    denominator = metric(latest, denominator_field)
    value = safe_divide(numerator, denominator)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[numerator_field, denominator_field],
            message=zero_denominator_message,
            period_record=latest,
            notes=[f"numerator={numerator}", f"denominator={denominator}"],
        )
    notes = [f"numerator={numerator_field}", f"denominator={denominator_field}"]
    if denominator_field == "shareholders_equity" and denominator is not None and denominator < 0:
        notes.append("Shareholders equity is negative; ratio is retained as raw calculated output.")
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=[latest],
        entity_type="quarterly_fundamentals",
        source_field=f"{numerator_field},{denominator_field}",
        period_start=period_start,
        period_end=period_end,
        notes=notes,
    )


def gross_margin(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="gross_margin",
        numerator_field="gross_profit",
        denominator_field="revenue",
        zero_denominator_message="Gross margin requires nonzero revenue and gross profit.",
    )


def operating_margin(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="operating_margin",
        numerator_field="operating_income",
        denominator_field="revenue",
        zero_denominator_message="Operating margin requires nonzero revenue and operating income.",
    )


def net_margin(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="net_margin",
        numerator_field="net_income",
        denominator_field="revenue",
        zero_denominator_message="Net margin requires nonzero revenue and net income.",
    )


def free_cash_flow_margin(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="free_cash_flow_margin",
        numerator_field="free_cash_flow",
        denominator_field="revenue",
        zero_denominator_message="Free cash flow margin requires nonzero revenue and free cash flow.",
    )


def operating_cash_flow_margin(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="operating_cash_flow_margin",
        numerator_field="operating_cash_flow",
        denominator_field="revenue",
        zero_denominator_message="Operating cash flow margin requires nonzero revenue and operating cash flow.",
    )


def debt_to_equity(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="debt_to_equity",
        numerator_field="total_debt",
        denominator_field="shareholders_equity",
        zero_denominator_message="Debt-to-equity requires nonzero shareholders equity and total debt.",
    )


def cash_to_debt(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="cash_to_debt",
        numerator_field="cash_and_equivalents",
        denominator_field="total_debt",
        zero_denominator_message="Cash-to-debt requires nonzero debt and cash.",
    )


def return_on_equity(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="return_on_equity",
        numerator_field="net_income",
        denominator_field="shareholders_equity",
        zero_denominator_message="Return on equity requires nonzero shareholders equity and net income.",
    )


def revenue_per_share(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ratio_signal(
        bundle,
        context,
        signal_name="revenue_per_share",
        numerator_field="revenue",
        denominator_field="shares_outstanding_diluted",
        zero_denominator_message="Revenue per share requires nonzero diluted shares outstanding and revenue.",
    )


def share_count_growth_yoy(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    latest = latest_quarter(bundle)
    prior = same_quarter_prior_year(bundle.quarterly_fundamentals, latest) if latest else None
    if latest is None or prior is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="share_count_growth_yoy",
            missing_inputs=["current_and_prior_year_diluted_share_count"],
            message="Share count growth requires current and same-quarter prior-year diluted shares.",
            period_record=latest,
        )
    value = percent_change(metric(latest, "shares_outstanding_diluted"), metric(prior, "shares_outstanding_diluted"))
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="share_count_growth_yoy",
            missing_inputs=["shares_outstanding_diluted"],
            message="Share count growth could not be calculated from available diluted share counts.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="share_count_growth_yoy",
        value=value,
        source_records=[latest, prior],
        entity_type="quarterly_fundamentals",
        source_field="shares_outstanding_diluted",
        period_start=period_start,
        period_end=period_end,
        notes=[
            f"current_period={latest.get('fiscal_year')}Q{latest.get('fiscal_quarter')}",
            f"prior_period={prior.get('fiscal_year')}Q{prior.get('fiscal_quarter')}",
        ],
    )


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "gross_margin": gross_margin,
    "operating_margin": operating_margin,
    "net_margin": net_margin,
    "free_cash_flow_margin": free_cash_flow_margin,
    "operating_cash_flow_margin": operating_cash_flow_margin,
    "debt_to_equity": debt_to_equity,
    "cash_to_debt": cash_to_debt,
    "return_on_equity": return_on_equity,
    "revenue_per_share": revenue_per_share,
    "share_count_growth_yoy": share_count_growth_yoy,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]

