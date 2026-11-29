"""Deterministic filters for M9 universe management."""

from __future__ import annotations

import re
from typing import Any


VALID_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.-]{0,9}$")
def apply_universe_filters(record: dict[str, Any], config: dict[str, Any], rules: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    exclusions: list[dict[str, Any]] = []
    ticker = record.get("ticker", "")
    filters = config.get("filters", {})
    if not ticker:
        exclusions.append(_exclusion(record, "blank_ticker", "Ticker is blank.", "hard", {}))
    elif not VALID_SYMBOL.match(ticker):
        exclusions.append(_exclusion(record, "invalid_symbol_format", "Ticker format is not supported.", "hard", {"ticker": ticker}))
    if record.get("manually_excluded"):
        exclusions.append(_exclusion(record, "manual_exclude", "Ticker is listed in manual_exclude.csv.", "hard", {}))
    if record.get("persistent_exclusion") and config.get("cleanup", {}).get("use_persistent_exclusions", True):
        exclusions.append(_exclusion(record, "persistent_exclusion", "Ticker is listed in persistent_exclusions.csv.", "hard", {}))
    name_type_text = " ".join(str(record.get(key) or "") for key in ("company_name", "security_type", "notes")).lower()
    if not filters.get("allow_etf", False) or not filters.get("allow_fund", False):
        if any(keyword.lower() in name_type_text for keyword in rules.get("excluded_security_keywords", []) if keyword.lower() in {"etf", "etn", "fund", "trust", "bond", "notes due"}):
            exclusions.append(_exclusion(record, "etf_or_fund", "Security appears to be an ETF, fund, trust, note, or bond.", "hard", {"text": name_type_text[:120]}))
    if not filters.get("allow_preferred", False) or not filters.get("allow_warrant", False) or not filters.get("allow_unit", False):
        if _matches_ticker_pattern(ticker, rules.get("excluded_ticker_patterns", [])) or any(keyword in name_type_text for keyword in ("preferred", "warrant", "rights", " unit")):
            exclusions.append(_exclusion(record, "preferred_or_warrant_or_unit", "Security appears to be a preferred share, warrant, right, or unit.", "hard", {"ticker": ticker}))
    exchange = str(record.get("exchange") or "").upper()
    if exchange and exchange in {value.upper() for value in rules.get("excluded_exchanges", [])} and not filters.get("allow_otc", False):
        exclusions.append(_exclusion(record, "otc_or_pink", "Security is listed on an excluded exchange.", "hard", {"exchange": exchange}))
    if not filters.get("allow_spac", False) and ("acquisition corp" in name_type_text or " spac" in name_type_text):
        exclusions.append(_exclusion(record, "spac_like", "Security appears to be SPAC-like.", "hard", {"text": name_type_text[:120]}))
    if record.get("errors"):
        exclusions.append(_exclusion(record, "provider_error", "Provider enrichment failed for ticker.", "hard", {"errors": record.get("errors")}))

    if not record.get("manually_included"):
        _numeric_filters(record, config, exclusions)
    else:
        _manual_include_soft_notes(record, config, exclusions)

    hard_exclusions = [item for item in exclusions if item["severity"] == "hard"]
    return not hard_exclusions, exclusions


def _numeric_filters(record: dict[str, Any], config: dict[str, Any], exclusions: list[dict[str, Any]]) -> None:
    filters = config.get("filters", {})
    latest_price = record.get("latest_price")
    market_cap = record.get("market_cap")
    liquidity = record.get("average_dollar_volume_30d")
    history_days = record.get("price_history_days")
    quality = record.get("provider_quality_score")
    if isinstance(latest_price, (int, float)) and latest_price < filters.get("min_price", 3):
        exclusions.append(_exclusion(record, "price_below_min", "Latest price is below configured minimum.", "hard", {"latest_price": latest_price}))
    if isinstance(market_cap, (int, float)):
        if market_cap < filters.get("min_market_cap", 0):
            exclusions.append(_exclusion(record, "market_cap_below_min", "Market cap is below configured minimum.", "hard", {"market_cap": market_cap}))
        if market_cap > filters.get("max_market_cap", float("inf")):
            exclusions.append(_exclusion(record, "market_cap_above_max", "Market cap is above configured maximum.", "hard", {"market_cap": market_cap}))
    elif not filters.get("allow_missing_market_cap", True):
        exclusions.append(_exclusion(record, "missing_required_data", "Market cap is missing.", "hard", {}))
    if isinstance(liquidity, (int, float)) and liquidity < filters.get("min_avg_dollar_volume_30d", 0):
        exclusions.append(_exclusion(record, "liquidity_below_min", "Average dollar volume is below configured minimum.", "hard", {"average_dollar_volume_30d": liquidity}))
    elif liquidity is None and record.get("provider_quality_score") is not None:
        exclusions.append(_exclusion(record, "missing_required_data", "Average dollar volume is missing.", "warning", {}))
    if isinstance(history_days, int) and history_days < filters.get("min_price_history_days", 120):
        exclusions.append(_exclusion(record, "insufficient_price_history", "Price history days are below configured minimum.", "hard", {"price_history_days": history_days}))
    if isinstance(quality, (int, float)) and quality < 0.5:
        severity = "hard" if config.get("cleanup", {}).get("auto_exclude_low_data_quality", False) else "warning"
        exclusions.append(_exclusion(record, "low_data_quality", "Provider data quality is low.", severity, {"provider_quality_score": quality}))


def _manual_include_soft_notes(record: dict[str, Any], config: dict[str, Any], exclusions: list[dict[str, Any]]) -> None:
    if record.get("market_cap") is None:
        exclusions.append(_exclusion(record, "missing_required_data", "Manual include has missing market cap.", "warning", {}))
    if record.get("average_dollar_volume_30d") is None:
        exclusions.append(_exclusion(record, "missing_required_data", "Manual include has missing liquidity data.", "warning", {}))


def _matches_ticker_pattern(ticker: str, patterns: list[str]) -> bool:
    return any(ticker.endswith(pattern.upper()) for pattern in patterns)


def _exclusion(record: dict[str, Any], reason_code: str, reason: str, severity: str, evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": record.get("ticker", ""),
        "reason_code": reason_code,
        "reason": reason,
        "severity": severity,
        "source": record.get("source", ""),
        "evidence": evidence,
        "suggested_action": "remove_candidate" if severity == "hard" else "review",
    }
