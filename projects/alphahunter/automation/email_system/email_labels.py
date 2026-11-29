"""Human-readable labels for polished Qavorel emails."""

from __future__ import annotations

import re
from typing import Any


LABELS = {
    "analysis_only": "Analysis only - event risk active",
    "blocked_hold_through_event": "Blocked - no-hold-through earnings rule",
    "blocked_low_liquidity": "Blocked - liquidity below threshold",
    "blocked_low_price": "Blocked - below minimum price",
    "blocked_missing_quote": "Blocked - quote unavailable",
    "blocked_wide_spread": "Blocked - spread too wide",
    "blocked_stale_quote": "Blocked - quote stale",
    "blocked_invalid_plan": "Blocked - setup plan unavailable",
    "blocked_news_severe_negative": "Blocked - severe negative news",
    "blocked_news_unavailable": "Blocked - news unavailable",
    "blocked_quote_stale": "Blocked - quote stale",
    "eligible_setup": "Eligible setup - review event risk",
    "analysis_only_event_risk": "Analysis only - earnings event risk active",
    "setup_not_available": "Setup not available - analysis only",
    "not_evaluated_early_block": "Not evaluated - blocked before setup engine",
    "analysis score only": "Analysis score only",
    "ohlcv_fresh": "Fresh OHLCV",
    "skipped_early_blocked": "Skipped - early blocked",
    "refreshed": "Refreshed",
    "local_cache": "Local cache",
    "yfinance": "yfinance",
    "fmp": "FMP",
    "partial": "Partial",
    "generated": "Generated",
    "not_checked_early_block": "News not checked - blocked before news step",
    "sandbox_eligible": "Sandbox eligible",
    "entry_ready": "Entry ready",
    "wait_for_pullback": "Wait for pullback",
    "trigger_pending": "Trigger pending",
    "news_unavailable": "News unavailable",
    "no_results": "Checked - no recent news",
    "cache_fresh": "Fresh cache",
    "cache_stale": "Stale cache",
    "rate_limited": "Rate limited",
    "not_configured": "Not configured",
    "usage_limit_reached": "Usage limit reached",
    "endpoint_access_restricted": "Restricted for current key/plan",
    "restricted": "Restricted for current key/plan",
    "passed": "Passed",
    "warning": "Warning",
    "blocked": "Blocked",
    "unavailable": "Unavailable",
    "stale": "Stale",
    "succeeded": "Succeeded",
    "failed": "Failed",
    "previewed": "Previewed",
    "placed": "Placed",
    "unknown": "Unknown",
    "strong risk-on": "Strong Risk-On",
    "constructive": "Constructive",
    "mixed": "Mixed",
    "risk-off": "Risk-Off",
    "severe risk-off": "Severe Risk-Off",
    "sector leadership": "Sector Leadership",
    "sector supportive": "Sector Supportive",
    "sector neutral": "Sector Neutral",
    "sector headwind": "Sector Headwind",
    "sector severe headwind": "Sector Severe Headwind",
    "allow_with_warning": "Allow with warning",
    "block_new_long_entries": "Block new long entries",
    "block_in_conservative_mode": "Block in conservative mode",
    "penalized": "Penalized",
    "boost": "Boost",
    "penalize": "Penalize",
}

RAW_LABEL_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+){1,}\b")


def human_label(value: Any, *, fallback: str = "Unavailable") -> str:
    if value is None or value == "":
        return fallback
    text = str(value)
    key = text.strip().lower()
    if key in LABELS:
        return LABELS[key]
    if "_" in key:
        return key.replace("_", " ").capitalize()
    return text


def replace_machine_labels(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        value = match.group(0)
        return human_label(value, fallback=value)

    return RAW_LABEL_RE.sub(repl, text)


def raw_machine_labels(text: str) -> list[str]:
    return sorted({item for item in RAW_LABEL_RE.findall(text or "") if item.lower() not in {"content_id"}})
