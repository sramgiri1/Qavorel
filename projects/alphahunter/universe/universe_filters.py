"""Pure, independently testable universe filter functions."""

from __future__ import annotations

from typing import Any

import universe_exclusions as reasons
from universe_types import UniverseCandidate, UniverseFilterResult


def _pass(message: str, observed: Any = None, required: Any = None) -> UniverseFilterResult:
    return UniverseFilterResult(True, "passed", message, observed, required, "info")


def _fail(reason_code: str, message: str, observed: Any, required: Any) -> UniverseFilterResult:
    return UniverseFilterResult(False, reason_code, message, observed, required, "exclude")


def has_valid_ticker(candidate: UniverseCandidate) -> UniverseFilterResult:
    ticker = candidate.ticker
    if ticker and isinstance(ticker, str):
        return _pass("Ticker is present.", ticker, "non-empty string")
    return _fail(reasons.MISSING_TICKER, "Ticker is missing.", ticker, "non-empty string")


def has_valid_company_profile(candidate: UniverseCandidate) -> UniverseFilterResult:
    if candidate.company and candidate.company.get("id") and candidate.company.get("company_name"):
        return _pass("Company profile is present.", candidate.company.get("id"), "valid company profile")
    return _fail(
        reasons.MISSING_COMPANY_PROFILE,
        "Valid company profile is missing.",
        candidate.company_result_status,
        "provider success with company id and name",
    )


def has_valid_security_record(candidate: UniverseCandidate) -> UniverseFilterResult:
    if candidate.security and candidate.security.get("id") and candidate.security.get("ticker"):
        return _pass("Security record is present.", candidate.security.get("id"), "valid security record")
    return _fail(
        reasons.MISSING_SECURITY_RECORD,
        "Valid security record is missing.",
        candidate.security_result_status,
        "provider success with security id and ticker",
    )


def is_active_security(candidate: UniverseCandidate, active_only: bool) -> UniverseFilterResult:
    active = None if candidate.security is None else candidate.security.get("active")
    if not active_only or active is True:
        return _pass("Security is active or active-only filter is disabled.", active, True)
    return _fail(reasons.INACTIVE_SECURITY, "Security is inactive.", active, True)


def is_allowed_security_type(candidate: UniverseCandidate, allowed_security_types: list[str]) -> UniverseFilterResult:
    security_type = None if candidate.security is None else candidate.security.get("security_type")
    if security_type in allowed_security_types:
        return _pass("Security type is allowed.", security_type, allowed_security_types)
    return _fail(
        reasons.SECURITY_TYPE_EXCLUDED,
        "Security type is not in the allowed list.",
        security_type,
        allowed_security_types,
    )


def is_not_excluded_security_type(candidate: UniverseCandidate, excluded_security_types: list[str]) -> UniverseFilterResult:
    security_type = None if candidate.security is None else candidate.security.get("security_type")
    if security_type not in excluded_security_types:
        return _pass("Security type is not excluded.", security_type, excluded_security_types)
    return _fail(
        reasons.SECURITY_TYPE_EXCLUDED,
        "Security type is explicitly excluded.",
        security_type,
        excluded_security_types,
    )


def is_allowed_exchange(candidate: UniverseCandidate, excluded_exchanges: list[str], allow_otc: bool) -> UniverseFilterResult:
    exchange = None if candidate.security is None else candidate.security.get("exchange")
    if allow_otc:
        return _pass("Exchange filter allows OTC/pink sheet names.", exchange, "allow_otc=true")
    if exchange not in excluded_exchanges:
        return _pass("Exchange is allowed.", exchange, excluded_exchanges)
    return _fail(reasons.EXCHANGE_EXCLUDED, "Exchange is excluded.", exchange, excluded_exchanges)


def is_primary_listing(candidate: UniverseCandidate, primary_listing_only: bool) -> UniverseFilterResult:
    primary_listing = None if candidate.security is None else candidate.security.get("primary_listing")
    if not primary_listing_only or primary_listing is True:
        return _pass("Security is primary listing or primary-listing filter is disabled.", primary_listing, True)
    return _fail(reasons.NON_PRIMARY_LISTING, "Security is not a primary listing.", primary_listing, True)


def is_country_allowed(candidate: UniverseCandidate, allowed_countries: list[str]) -> UniverseFilterResult:
    country = None if candidate.company is None else candidate.company.get("country")
    if country in allowed_countries:
        return _pass("Company country is allowed.", country, allowed_countries)
    return _fail(reasons.COUNTRY_NOT_ALLOWED, "Company country is not allowed.", country, allowed_countries)


def passes_market_cap_range(
    market_cap: float | None,
    *,
    min_market_cap: float,
    max_market_cap: float,
    allow_missing_market_cap: bool,
) -> UniverseFilterResult:
    if market_cap is None:
        if allow_missing_market_cap:
            return _pass("Market cap missing but allowed by config.", market_cap, "market cap or allow_missing_market_cap")
        return _fail(reasons.MARKET_CAP_MISSING, "Market cap is missing.", market_cap, "market cap required")
    if market_cap < min_market_cap:
        return _fail(reasons.MARKET_CAP_BELOW_MIN, "Market cap is below the minimum.", market_cap, min_market_cap)
    if market_cap > max_market_cap:
        return _fail(reasons.MARKET_CAP_ABOVE_MAX, "Market cap is above the maximum.", market_cap, max_market_cap)
    return _pass("Market cap is within range.", market_cap, [min_market_cap, max_market_cap])


def passes_min_share_price(share_price: float | None, min_share_price: float) -> UniverseFilterResult:
    if share_price is not None and share_price >= min_share_price:
        return _pass("Share price is above minimum.", share_price, min_share_price)
    return _fail(reasons.SHARE_PRICE_BELOW_MIN, "Share price is below minimum or missing.", share_price, min_share_price)


def has_sufficient_price_history(price_history_days: int, min_price_history_days: int) -> UniverseFilterResult:
    if price_history_days >= min_price_history_days:
        return _pass("Price history has enough records.", price_history_days, min_price_history_days)
    return _fail(
        reasons.INSUFFICIENT_PRICE_HISTORY,
        "Price history has too few records.",
        price_history_days,
        min_price_history_days,
    )


def passes_average_daily_dollar_volume(
    average_daily_dollar_volume: float | None,
    *,
    min_average_daily_dollar_volume: float,
    allow_missing_volume: bool,
) -> UniverseFilterResult:
    if average_daily_dollar_volume is None:
        if allow_missing_volume:
            return _pass("Dollar volume missing but allowed by config.", None, "volume or allow_missing_volume")
        return _fail(
            reasons.DOLLAR_VOLUME_BELOW_MIN,
            "Average daily dollar volume is missing.",
            None,
            min_average_daily_dollar_volume,
        )
    if average_daily_dollar_volume >= min_average_daily_dollar_volume:
        return _pass(
            "Average daily dollar volume is above minimum.",
            average_daily_dollar_volume,
            min_average_daily_dollar_volume,
        )
    return _fail(
        reasons.DOLLAR_VOLUME_BELOW_MIN,
        "Average daily dollar volume is below minimum.",
        average_daily_dollar_volume,
        min_average_daily_dollar_volume,
    )


def no_duplicate_share_class_conflict(
    candidate: UniverseCandidate,
    seen_company_ids: set[str],
    allow_duplicate_share_classes: bool,
) -> UniverseFilterResult:
    company_id = None if candidate.company is None else candidate.company.get("id")
    if allow_duplicate_share_classes or company_id is None or company_id not in seen_company_ids:
        return _pass("No duplicate share-class conflict.", company_id, "unique company id")
    return _fail(
        reasons.DUPLICATE_SHARE_CLASS,
        "Duplicate share class for company is not allowed.",
        company_id,
        "unique company id",
    )


def has_acceptable_data_quality(data_quality: dict[str, Any], min_score: float = 0.5) -> UniverseFilterResult:
    status = data_quality.get("quality_status")
    completeness = data_quality.get("completeness_score", 0)
    if status in {"valid", "partial"} and completeness >= min_score:
        return _pass("Data quality is acceptable.", {"status": status, "completeness": completeness}, min_score)
    return _fail(
        reasons.DATA_QUALITY_TOO_LOW,
        "Data quality is below threshold.",
        {"status": status, "completeness": completeness},
        min_score,
    )
