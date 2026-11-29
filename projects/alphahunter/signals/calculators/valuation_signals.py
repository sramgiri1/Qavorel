"""Valuation signal calculators."""

from __future__ import annotations

from typing import Callable

from signal_math import percent_change, safe_divide, same_quarter_prior_year, trailing_twelve_months
from signal_types import SignalCalculationContext, SignalInputBundle, SignalResult

from calculators._helpers import (
    adjusted_price,
    error_signal,
    latest_quarter,
    metric,
    ordered_prices,
    ordered_quarters,
    period_from_record,
    success_signal,
)


def _latest_price(bundle: SignalInputBundle) -> tuple[dict | None, float | None]:
    prices = ordered_prices(bundle)
    if not prices:
        return None, None
    return prices[-1], adjusted_price(prices[-1])


def _market_cap_value(bundle: SignalInputBundle) -> tuple[float | None, list[dict], list[str]]:
    if bundle.security is None:
        return None, [], []
    market_cap = metric(bundle.security, "market_cap")
    if market_cap is not None:
        return market_cap, [bundle.security], []
    shares = metric(bundle.security, "shares_outstanding")
    price_record, price = _latest_price(bundle)
    if shares is not None and price is not None and price_record is not None:
        return shares * price, [bundle.security, price_record], ["Market cap calculated from shares_outstanding * latest adjusted close."]
    return None, [bundle.security], []


def market_cap(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    value, records, notes = _market_cap_value(bundle)
    latest = latest_quarter(bundle)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="market_cap",
            missing_inputs=["security.market_cap", "security.shares_outstanding", "latest_price"],
            message="Market cap is unavailable and cannot be derived from shares and price.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="market_cap",
        value=value,
        source_records=records,
        entity_type="security",
        source_field="market_cap,shares_outstanding,adjusted_close",
        period_start=period_start,
        period_end=period_end,
        notes=notes,
    )


def _ttm_signal(
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    *,
    signal_name: str,
    ttm_field: str,
) -> SignalResult:
    market_cap_value, market_cap_records, notes = _market_cap_value(bundle)
    quarters = ordered_quarters(bundle)
    ttm_value = trailing_twelve_months(quarters, ttm_field)
    latest = quarters[-1] if quarters else None
    if market_cap_value is None or ttm_value is None:
        missing = []
        if market_cap_value is None:
            missing.append("market_cap")
        if ttm_value is None:
            missing.append(f"trailing_12_month_{ttm_field}")
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=missing,
            message=f"{signal_name} requires market cap and four quarters of {ttm_field}.",
            period_record=latest,
        )
    value = safe_divide(market_cap_value, ttm_value)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name=signal_name,
            missing_inputs=[f"nonzero_trailing_12_month_{ttm_field}"],
            message=f"{signal_name} denominator is missing or zero.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=value,
        source_records=market_cap_records + quarters[-4:],
        entity_type="valuation_inputs",
        source_field=f"market_cap,{ttm_field}",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"ttm_{ttm_field}={ttm_value}"],
    )


def price_to_sales_ttm(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ttm_signal(bundle, context, signal_name="price_to_sales_ttm", ttm_field="revenue")


def price_to_free_cash_flow_ttm(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    return _ttm_signal(bundle, context, signal_name="price_to_free_cash_flow_ttm", ttm_field="free_cash_flow")


def earnings_yield_ttm(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    market_cap_value, market_cap_records, notes = _market_cap_value(bundle)
    quarters = ordered_quarters(bundle)
    ttm_net_income = trailing_twelve_months(quarters, "net_income")
    latest = quarters[-1] if quarters else None
    if market_cap_value is None or ttm_net_income is None:
        missing = []
        if market_cap_value is None:
            missing.append("market_cap")
        if ttm_net_income is None:
            missing.append("trailing_12_month_net_income")
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="earnings_yield_ttm",
            missing_inputs=missing,
            message="Earnings yield requires market cap and four quarters of net income.",
            period_record=latest,
        )
    value = safe_divide(ttm_net_income, market_cap_value)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="earnings_yield_ttm",
            missing_inputs=["nonzero_market_cap"],
            message="Market cap is missing or zero.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="earnings_yield_ttm",
        value=value,
        source_records=market_cap_records + quarters[-4:],
        entity_type="valuation_inputs",
        source_field="market_cap,net_income",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"ttm_net_income={ttm_net_income}"],
    )


def revenue_growth_adjusted_price_to_sales(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    market_cap_value, market_cap_records, notes = _market_cap_value(bundle)
    quarters = ordered_quarters(bundle)
    latest = quarters[-1] if quarters else None
    prior = same_quarter_prior_year(quarters, latest) if latest else None
    ttm_revenue = trailing_twelve_months(quarters, "revenue")
    revenue_growth = percent_change(metric(latest, "revenue"), metric(prior, "revenue"))
    if market_cap_value is None or ttm_revenue is None or revenue_growth is None:
        missing = []
        if market_cap_value is None:
            missing.append("market_cap")
        if ttm_revenue is None:
            missing.append("trailing_12_month_revenue")
        if revenue_growth is None:
            missing.append("revenue_growth_yoy")
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="revenue_growth_adjusted_price_to_sales",
            missing_inputs=missing,
            message="Growth-adjusted P/S requires market cap, TTM revenue, and nonzero YoY revenue growth.",
            period_record=latest,
        )
    price_to_sales = safe_divide(market_cap_value, ttm_revenue)
    growth_percentage_points = revenue_growth * 100
    value = safe_divide(price_to_sales, growth_percentage_points)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="revenue_growth_adjusted_price_to_sales",
            missing_inputs=["nonzero_revenue_growth_percentage_points"],
            message="YoY revenue growth in percentage points is missing or zero.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    source_records = market_cap_records + quarters[-4:]
    if prior:
        source_records.append(prior)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="revenue_growth_adjusted_price_to_sales",
        value=value,
        source_records=source_records,
        entity_type="valuation_inputs",
        source_field="market_cap,revenue",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [
            f"price_to_sales_ttm={price_to_sales}",
            f"revenue_growth_percentage_points={growth_percentage_points}",
            "Formula uses revenue growth in percentage points, not decimal form.",
        ],
    )


def enterprise_value_to_sales(bundle: SignalInputBundle, context: SignalCalculationContext) -> SignalResult:
    market_cap_value, market_cap_records, notes = _market_cap_value(bundle)
    quarters = ordered_quarters(bundle)
    latest = quarters[-1] if quarters else None
    ttm_revenue = trailing_twelve_months(quarters, "revenue")
    debt = metric(latest, "total_debt")
    cash = metric(latest, "cash_and_equivalents")
    if market_cap_value is None or ttm_revenue is None or debt is None or cash is None:
        missing = []
        if market_cap_value is None:
            missing.append("market_cap")
        if ttm_revenue is None:
            missing.append("trailing_12_month_revenue")
        if debt is None:
            missing.append("total_debt")
        if cash is None:
            missing.append("cash_and_equivalents")
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="enterprise_value_to_sales",
            missing_inputs=missing,
            message="EV/Sales requires market cap, debt, cash, and four quarters of revenue.",
            period_record=latest,
        )
    enterprise_value = market_cap_value + debt - cash
    value = safe_divide(enterprise_value, ttm_revenue)
    if value is None:
        return error_signal(
            bundle=bundle,
            context=context,
            signal_name="enterprise_value_to_sales",
            missing_inputs=["nonzero_trailing_12_month_revenue"],
            message="TTM revenue is missing or zero.",
            period_record=latest,
        )
    period_start, period_end = period_from_record(latest, context)
    return success_signal(
        bundle=bundle,
        context=context,
        signal_name="enterprise_value_to_sales",
        value=value,
        source_records=market_cap_records + quarters[-4:],
        entity_type="valuation_inputs",
        source_field="market_cap,total_debt,cash_and_equivalents,revenue",
        period_start=period_start,
        period_end=period_end,
        notes=notes + [f"enterprise_value={enterprise_value}", f"ttm_revenue={ttm_revenue}"],
    )


CALCULATORS: dict[str, Callable[[SignalInputBundle, SignalCalculationContext], SignalResult]] = {
    "market_cap": market_cap,
    "price_to_sales_ttm": price_to_sales_ttm,
    "price_to_free_cash_flow_ttm": price_to_free_cash_flow_ttm,
    "earnings_yield_ttm": earnings_yield_ttm,
    "revenue_growth_adjusted_price_to_sales": revenue_growth_adjusted_price_to_sales,
    "enterprise_value_to_sales": enterprise_value_to_sales,
}


def calculate_all(bundle: SignalInputBundle, context: SignalCalculationContext) -> list[SignalResult]:
    return [calculator(bundle, context) for calculator in CALCULATORS.values()]

