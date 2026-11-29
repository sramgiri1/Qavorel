"""Canonical universe exclusion reason codes."""

MISSING_TICKER = "missing_ticker"
MISSING_COMPANY_PROFILE = "missing_company_profile"
MISSING_SECURITY_RECORD = "missing_security_record"
INACTIVE_SECURITY = "inactive_security"
SECURITY_TYPE_EXCLUDED = "security_type_excluded"
EXCHANGE_EXCLUDED = "exchange_excluded"
NON_PRIMARY_LISTING = "non_primary_listing"
COUNTRY_NOT_ALLOWED = "country_not_allowed"
MARKET_CAP_BELOW_MIN = "market_cap_below_min"
MARKET_CAP_ABOVE_MAX = "market_cap_above_max"
MARKET_CAP_MISSING = "market_cap_missing"
SHARE_PRICE_BELOW_MIN = "share_price_below_min"
INSUFFICIENT_PRICE_HISTORY = "insufficient_price_history"
DOLLAR_VOLUME_BELOW_MIN = "dollar_volume_below_min"
DUPLICATE_SHARE_CLASS = "duplicate_share_class"
DATA_QUALITY_TOO_LOW = "data_quality_too_low"
PROVIDER_NO_DATA = "provider_no_data"
PROVIDER_VALIDATION_ERROR = "provider_validation_error"
UNKNOWN_ERROR = "unknown_error"

ALL_REASON_CODES = {
    MISSING_TICKER,
    MISSING_COMPANY_PROFILE,
    MISSING_SECURITY_RECORD,
    INACTIVE_SECURITY,
    SECURITY_TYPE_EXCLUDED,
    EXCHANGE_EXCLUDED,
    NON_PRIMARY_LISTING,
    COUNTRY_NOT_ALLOWED,
    MARKET_CAP_BELOW_MIN,
    MARKET_CAP_ABOVE_MAX,
    MARKET_CAP_MISSING,
    SHARE_PRICE_BELOW_MIN,
    INSUFFICIENT_PRICE_HISTORY,
    DOLLAR_VOLUME_BELOW_MIN,
    DUPLICATE_SHARE_CLASS,
    DATA_QUALITY_TOO_LOW,
    PROVIDER_NO_DATA,
    PROVIDER_VALIDATION_ERROR,
    UNKNOWN_ERROR,
}
