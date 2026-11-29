"""Normalize FMP payloads into AlphaHunter provider data."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .provider_types import ProviderField, TickerData


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def map_fmp_payload(ticker: str, payload: dict[str, Any], fetched_at: str | None = None) -> TickerData:
    fetched_at = fetched_at or utc_now()
    profile = _first(payload.get("profile"))
    quote = _first(payload.get("quote"))
    income = _rows(payload.get("income_statement"))
    balance = _rows(payload.get("balance_sheet"))
    cash_flow = _rows(payload.get("cash_flow_statement"))
    metrics = _rows(payload.get("key_metrics"))
    ratios = _rows(payload.get("ratios"))
    earnings = _rows(payload.get("earnings_calendar"))
    news = _rows(payload.get("stock_news"))
    historical = payload.get("historical_prices")

    income0 = _first(income)
    balance0 = _first(balance)
    cash0 = _first(cash_flow)
    metrics0 = _first(metrics)
    ratios0 = _first(ratios)

    revenue = _number(income0.get("revenue"))
    revenue_ttm = _ttm(income, "revenue")
    gross_profit = _number(income0.get("grossProfit"))
    operating_income = _number(income0.get("operatingIncome"))
    net_income = _number(income0.get("netIncome"))
    eps = _number(income0.get("eps") or income0.get("epsdiluted"))
    prior_eps = _number((_at(income, 4) or _at(income, 1)).get("eps") or (_at(income, 4) or _at(income, 1)).get("epsdiluted"))
    operating_cash_flow = _number(cash0.get("operatingCashFlow") or cash0.get("netCashProvidedByOperatingActivities"))
    capital_expenditure = _number(cash0.get("capitalExpenditure") or cash0.get("capitalExpenditures"))
    free_cash_flow = _number(cash0.get("freeCashFlow"))
    formulas_used: dict[str, str] = {}
    if free_cash_flow is None and operating_cash_flow is not None and capital_expenditure is not None:
        free_cash_flow = operating_cash_flow - capital_expenditure
        formulas_used["free_cash_flow"] = "operating_cash_flow - capital_expenditures"
    free_cash_flow_ttm = _ttm(cash_flow, "freeCashFlow")
    if free_cash_flow_ttm is None:
        ocf_ttm = _ttm(cash_flow, "operatingCashFlow") or _ttm(cash_flow, "netCashProvidedByOperatingActivities")
        capex_ttm = _ttm(cash_flow, "capitalExpenditure") or _ttm(cash_flow, "capitalExpenditures")
        if ocf_ttm is not None and capex_ttm is not None:
            free_cash_flow_ttm = ocf_ttm - capex_ttm
            formulas_used["free_cash_flow_ttm"] = "operating_cash_flow_ttm - capital_expenditures_ttm"

    total_debt = _number(balance0.get("totalDebt") or _sum_optional(balance0.get("shortTermDebt"), balance0.get("longTermDebt")))
    total_cash = _number(balance0.get("cashAndCashEquivalents") or balance0.get("cashAndShortTermInvestments"))
    shareholders_equity = _number(balance0.get("totalStockholdersEquity") or balance0.get("totalShareholderEquity"))
    debt_to_equity = _number(metrics0.get("debtToEquityTTM") or ratios0.get("debtEquityRatio"))
    if debt_to_equity is None and total_debt is not None and shareholders_equity not in (None, 0):
        debt_to_equity = total_debt / shareholders_equity
        formulas_used["debt_to_equity"] = "total_debt / shareholders_equity"

    gross_margin = _number(metrics0.get("grossProfitMarginTTM") or ratios0.get("grossProfitMargin"))
    if gross_margin is None:
        gross_margin = _ratio(gross_profit, revenue)
        if gross_margin is not None:
            formulas_used["gross_margin"] = "gross_profit / revenue"
    operating_margin = _number(metrics0.get("operatingProfitMarginTTM") or ratios0.get("operatingProfitMargin"))
    if operating_margin is None:
        operating_margin = _ratio(operating_income, revenue)
        if operating_margin is not None:
            formulas_used["operating_margin"] = "operating_income / revenue"
    profit_margin = _number(metrics0.get("netProfitMarginTTM") or ratios0.get("netProfitMargin"))
    if profit_margin is None:
        profit_margin = _ratio(net_income, revenue)
        if profit_margin is not None:
            formulas_used["profit_margin"] = "net_income / revenue"

    return_on_equity = _number(metrics0.get("roeTTM") or ratios0.get("returnOnEquity"))
    if return_on_equity is None:
        return_on_equity = _ratio(net_income, shareholders_equity)
        if return_on_equity is not None:
            formulas_used["return_on_equity"] = "net_income / shareholders_equity"

    price_history = _price_history(historical)
    latest_price = _number(quote.get("price") or quote.get("previousClose") or profile.get("price"))
    shares_outstanding = _number(quote.get("sharesOutstanding") or profile.get("sharesOutstanding"))
    average_volume = _number(quote.get("avgVolume") or profile.get("volAvg"))
    market_cap = _number(profile.get("mktCap") or profile.get("marketCap") or quote.get("marketCap"))
    latest_price_time = quote.get("timestamp") or quote.get("date")
    if isinstance(latest_price_time, (int, float)):
        latest_price_time = datetime.fromtimestamp(latest_price_time, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    data = TickerData(
        ticker=ticker,
        company_name=profile.get("companyName") or quote.get("name") or ticker,
        sector=profile.get("sector"),
        industry=profile.get("industry"),
        description=profile.get("description"),
        exchange=profile.get("exchangeShortName") or profile.get("exchange"),
        country=profile.get("country"),
        currency=profile.get("currency"),
        latest_price=latest_price,
        latest_price_time=str(latest_price_time) if latest_price_time else None,
        market_cap=market_cap,
        shares_outstanding=shares_outstanding,
        average_volume=average_volume,
        average_dollar_volume_30d=(latest_price * average_volume) if latest_price is not None and average_volume is not None else None,
        price_history=price_history,
        revenue=revenue,
        revenue_ttm=revenue_ttm,
        revenue_growth=_revenue_growth(income),
        earnings_growth=_growth(eps, prior_eps),
        gross_margin=gross_margin,
        operating_margin=operating_margin,
        profit_margin=profit_margin,
        free_cash_flow=free_cash_flow,
        free_cash_flow_ttm=free_cash_flow_ttm,
        total_debt=total_debt,
        total_cash=total_cash,
        shareholders_equity=shareholders_equity,
        debt_to_equity=debt_to_equity,
        return_on_equity=return_on_equity,
        earnings_date=_earnings_date(earnings),
        upcoming_earnings_date=_earnings_date(earnings),
        recent_news=_news_rows(news),
        formulas_used=formulas_used,
        primary_provider="fmp",
    )
    data.missing_fields = _missing_fields(data)
    data.provider_sources = _sources_for(data, fetched_at)
    data.field_sources = dict(data.provider_sources)
    data.data_quality_score = _mapping_quality(data)
    data.data_quality_band = _quality_band(data.data_quality_score)
    return data


def _sources_for(data: TickerData, fetched_at: str) -> dict[str, dict[str, Any]]:
    endpoint_by_field = {
        "company_name": "/stable/profile?symbol={ticker}",
        "sector": "/stable/profile?symbol={ticker}",
        "industry": "/stable/profile?symbol={ticker}",
        "description": "/stable/profile?symbol={ticker}",
        "exchange": "/stable/profile?symbol={ticker}",
        "country": "/stable/profile?symbol={ticker}",
        "currency": "/stable/profile?symbol={ticker}",
        "market_cap": "/stable/profile?symbol={ticker}",
        "latest_price": "/stable/quote?symbol={ticker}",
        "latest_price_time": "/stable/quote?symbol={ticker}",
        "shares_outstanding": "/stable/quote?symbol={ticker}",
        "average_volume": "/stable/quote?symbol={ticker}",
        "average_dollar_volume_30d": "/stable/quote?symbol={ticker}",
        "price_history": "/stable/historical-price-eod/full?symbol={ticker}",
        "revenue": "/stable/income-statement?symbol={ticker}",
        "revenue_ttm": "/stable/income-statement?symbol={ticker}",
        "revenue_growth": "/stable/income-statement?symbol={ticker}",
        "earnings_growth": "/stable/income-statement?symbol={ticker}",
        "gross_margin": "/stable/income-statement?symbol={ticker}",
        "operating_margin": "/stable/income-statement?symbol={ticker}",
        "profit_margin": "/stable/income-statement?symbol={ticker}",
        "free_cash_flow": "/stable/cash-flow-statement?symbol={ticker}",
        "free_cash_flow_ttm": "/stable/cash-flow-statement?symbol={ticker}",
        "total_debt": "/stable/balance-sheet-statement?symbol={ticker}",
        "total_cash": "/stable/balance-sheet-statement?symbol={ticker}",
        "shareholders_equity": "/stable/balance-sheet-statement?symbol={ticker}",
        "debt_to_equity": "/stable/balance-sheet-statement?symbol={ticker}",
        "return_on_equity": "/stable/ratios?symbol={ticker}",
        "earnings_date": None,
        "upcoming_earnings_date": None,
        "recent_news": None,
    }
    ignored = {"provider_sources", "field_sources", "formulas_used", "missing_fields", "stale_fields", "warnings", "errors", "provider_conflicts", "confidence_adjustment", "data_quality", "primary_provider", "data_quality_score", "data_quality_band"}
    sources = {}
    for field, value in data.to_dict().items():
        if field in ignored or value in (None, [], {}):
            continue
        sources[field] = ProviderField(
            value=value,
            provider="fmp",
            fetched_at=fetched_at,
            confidence=0.92,
            notes=["FMP normalized field"],
            source_endpoint=endpoint_by_field.get(field),
        ).to_dict()
    return sources


def _missing_fields(data: TickerData) -> list[str]:
    important = [
        "latest_price",
        "market_cap",
        "price_history",
        "revenue_growth",
        "gross_margin",
        "operating_margin",
        "profit_margin",
        "free_cash_flow",
        "debt_to_equity",
        "sector",
        "industry",
    ]
    missing = []
    for field in important:
        value = getattr(data, field)
        if value in (None, [], {}):
            missing.append(field)
    return missing


def _mapping_quality(data: TickerData) -> float:
    score = 1.0
    penalties = {
        "latest_price": 0.25,
        "market_cap": 0.10,
        "price_history": 0.15,
        "revenue_growth": 0.10,
        "free_cash_flow": 0.05,
        "debt_to_equity": 0.05,
        "sector": 0.04,
        "industry": 0.04,
    }
    for field in data.missing_fields:
        score -= penalties.get(field, 0.03)
    return round(max(0.0, min(1.0, score)), 3)


def _quality_band(score: float | None) -> str:
    score = score if score is not None else 0.0
    if score >= 0.85:
        return "high"
    if score >= 0.65:
        return "medium"
    if score >= 0.40:
        return "low"
    return "very_low"


def _rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict) and isinstance(value.get("historical"), list):
        return [row for row in value["historical"] if isinstance(row, dict)]
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def _first(value: Any) -> dict[str, Any]:
    rows = _rows(value)
    return rows[0] if rows else {}


def _at(rows: list[dict[str, Any]], index: int) -> dict[str, Any]:
    return rows[index] if len(rows) > index else {}


def _ttm(rows: list[dict[str, Any]], field_name: str) -> float | None:
    values = [_number(row.get(field_name)) for row in rows[:4]]
    if len(values) < 4 or any(value is None for value in values):
        return None
    return sum(value for value in values if value is not None)


def _revenue_growth(income: list[dict[str, Any]]) -> float | None:
    current_ttm = _ttm(income, "revenue")
    prior_ttm = _ttm(income[4:], "revenue") if len(income) >= 8 else None
    if current_ttm is not None and prior_ttm not in (None, 0):
        return _growth(current_ttm, prior_ttm)
    current = _number(_at(income, 0).get("revenue"))
    prior = _number((_at(income, 4) or _at(income, 1)).get("revenue"))
    return _growth(current, prior)


def _growth(current: Any, prior: Any) -> float | None:
    current_number = _number(current)
    prior_number = _number(prior)
    if current_number is None or prior_number in (None, 0):
        return None
    return (current_number - prior_number) / abs(prior_number)


def _ratio(numerator: Any, denominator: Any) -> float | None:
    numerator_number = _number(numerator)
    denominator_number = _number(denominator)
    if numerator_number is None or denominator_number in (None, 0):
        return None
    return numerator_number / denominator_number


def _sum_optional(*values: Any) -> float | None:
    numbers = [_number(value) for value in values]
    if any(value is None for value in numbers):
        return None
    return sum(value for value in numbers if value is not None)


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _price_history(payload: Any) -> list[dict[str, Any]]:
    rows = _rows(payload)
    output = []
    for row in rows:
        close = _number(row.get("close"))
        adjusted = _number(row.get("adjClose") or row.get("adjusted_close"))
        output.append({
            "date": row.get("date"),
            "open": _number(row.get("open")),
            "high": _number(row.get("high")),
            "low": _number(row.get("low")),
            "close": close,
            "adjusted_close": adjusted if adjusted is not None else close,
            "volume": _number(row.get("volume")),
        })
    return [row for row in output if row.get("date")]


def _earnings_date(rows: list[dict[str, Any]]) -> str | None:
    for row in rows:
        value = row.get("date") or row.get("epsDate")
        if value:
            return str(value)
    return None


def _news_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for row in rows[:10]:
        output.append({
            "date": row.get("publishedDate") or row.get("date"),
            "title": row.get("title"),
            "url": row.get("url"),
            "site": row.get("site"),
        })
    return [row for row in output if row.get("title") or row.get("url")]
