"""Refresh digest card prices from live quote-style data before rendering."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .digest_types import DigestSection


PRICE_REFRESH_SECTION_IDS = {
    "sp500_movers",
    "sp500_top5",
    "emerging_leaders",
    "research_plans",
    "earnings_candidates",
}


def refresh_digest_prices(sections: list[DigestSection], config: dict[str, Any]) -> dict[str, Any]:
    """Refresh displayed current prices for digest cards.

    This is a final safety layer. Scanner modules may still use cached OHLCV for
    long-horizon indicators, but user-facing setup cards and sandbox sources
    should not carry stale "current" prices into the digest.
    """

    if bool(config.get("disable_digest_price_refresh")):
        return {"enabled": False, "refreshed_count": 0, "warnings": []}
    provider_mode = str(config.get("_provider_mode") or "").strip().lower()
    if not bool(config.get("force_digest_price_refresh")) and provider_mode in {"", "cache-only", "local-outputs-only"}:
        return {"enabled": False, "refreshed_count": 0, "warnings": []}
    rows: list[dict[str, Any]] = []
    symbols: list[str] = []
    for section in sections:
        if section.section_id not in PRICE_REFRESH_SECTION_IDS:
            continue
        for item in section.items:
            if not isinstance(item, dict):
                continue
            ticker = str(item.get("ticker") or "").upper().strip()
            if not ticker or ticker in symbols:
                continue
            symbols.append(ticker)
            rows.append(item)
    quotes = _fetch_yfinance_quotes(symbols)
    warnings: list[str] = []
    refreshed = 0
    for item in rows:
        ticker = str(item.get("ticker") or "").upper().strip()
        quote = quotes.get(ticker)
        if not quote:
            item["price_freshness"] = "quote_refresh_unavailable"
            item["quote_validation_status"] = "unavailable"
            warnings.append(f"{ticker}: quote refresh unavailable")
            continue
        previous = _number(item.get("current_price"))
        latest = quote["last_price"]
        item["previous_digest_current_price"] = previous
        item["current_price"] = latest
        item["latest_price"] = latest
        item["price_freshness"] = "fresh_quote_refreshed"
        item["quote_validation_status"] = "passed"
        item["quote_provider"] = quote["provider"]
        item["quote_realtime_status"] = quote["realtime_status"]
        item["quote_freshness_status"] = "fresh"
        item["quote_fetched_at"] = quote["fetched_at"]
        if quote.get("bid") is not None:
            item["quote_bid"] = quote.get("bid")
        if quote.get("ask") is not None:
            item["quote_ask"] = quote.get("ask")
        if quote.get("spread_bps") is not None:
            item["quote_spread_bps"] = quote.get("spread_bps")
        _refresh_reward_risk(item)
        _refresh_entry_relationship(item)
        refreshed += 1
    return {
        "enabled": True,
        "provider": "yfinance",
        "refreshed_count": refreshed,
        "requested_count": len(symbols),
        "warnings": warnings,
    }


def _fetch_yfinance_quotes(symbols: list[str]) -> dict[str, dict[str, Any]]:
    if not symbols:
        return {}
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return {}
    fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    quotes: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        try:
            info = yf.Ticker(symbol).fast_info
            last_price = _number(getattr(info, "last_price", None))
            if last_price is None:
                continue
            bid = _number(getattr(info, "bid", None))
            ask = _number(getattr(info, "ask", None))
            spread_bps = None
            if bid is not None and ask is not None and ask >= bid and last_price > 0:
                spread_bps = round(((ask - bid) / last_price) * 10000, 2)
            quotes[symbol] = {
                "provider": "yfinance",
                "last_price": round(last_price, 2),
                "bid": bid,
                "ask": ask,
                "spread_bps": spread_bps,
                "realtime_status": "delayed",
                "fetched_at": fetched_at,
            }
        except Exception:
            continue
    return quotes


def _refresh_reward_risk(item: dict[str, Any]) -> None:
    current = _number(item.get("current_price"))
    target = _number(item.get("target_2"))
    invalidation = _number(item.get("invalidation_level") or item.get("invalidation"))
    if current is None or target is None or invalidation is None:
        return
    risk = current - invalidation
    reward = target - current
    if risk <= 0 or reward <= 0:
        item["rr_from_current_price_to_target_2"] = None
        item["current_price_rr_label"] = "Not favorable"
        item["reward_risk"] = "N/A"
        return
    rr = round(reward / risk, 2)
    item["rr_from_current_price_to_target_2"] = rr
    item["current_price_rr_label"] = _rr_label(rr)
    item["reward_risk"] = f"{rr:.2f}R"


def _refresh_entry_relationship(item: dict[str, Any]) -> None:
    current = _number(item.get("current_price"))
    low, high = _entry_zone(item)
    if current is None or low is None or high is None:
        return
    item["is_current_price_inside_entry_zone"] = low <= current <= high
    item["is_current_price_above_entry_zone"] = current > high
    item["is_current_price_below_entry_zone"] = current < low
    target = _number(item.get("target_2"))
    invalidation = _number(item.get("invalidation_level") or item.get("invalidation"))
    invalid_current_geometry = bool(
        (target is not None and target <= current)
        or (invalidation is not None and invalidation >= current)
    )
    if invalid_current_geometry:
        item["readiness_badge"] = "Plan Repair Needed"
        item["actionability_status"] = "Invalid Plan"
        item["plan_status"] = "Invalid Plan at Refreshed Price"
        item["next_action_condition"] = "Rebuild entry, target, and invalidation levels using the refreshed quote."
        return
    if low <= current <= high:
        if str(item.get("readiness_badge") or "").strip() in {"", "Ready Now", "Wait for Pullback", "Plan Repair Needed"}:
            item["readiness_badge"] = "Ready Now"
        item["actionability_status"] = "Entry Zone Active"
        if str(item.get("plan_status") or "").strip() in {"", "Wait for Pullback", "Invalid Plan at Refreshed Price"}:
            item["plan_status"] = "Entry Zone Active"
        item["next_action_condition"] = "Current refreshed quote is inside the entry zone."
    elif current > high:
        item["readiness_badge"] = "Wait for Pullback"
        item["actionability_status"] = "Wait for Pullback"
        item["plan_status"] = "Wait for Pullback"
        item["next_action_condition"] = f"Watch for price to return to ${low:.2f} - ${high:.2f}."
    else:
        item["readiness_badge"] = "Wait for Entry Zone"
        item["actionability_status"] = "Wait for Entry Zone"
        item["plan_status"] = "Wait for Entry Zone"
        item["next_action_condition"] = f"Watch for price to rise into ${low:.2f} - ${high:.2f}."


def _entry_zone(item: dict[str, Any]) -> tuple[float | None, float | None]:
    low = _number(item.get("ideal_entry_low") or item.get("entry_low"))
    high = _number(item.get("ideal_entry_high") or item.get("entry_high"))
    if low is not None and high is not None:
        return low, high
    text = str(item.get("ideal_entry_zone") or item.get("entry_zone") or "")
    values: list[float] = []
    token = ""
    for char in text:
        if char.isdigit() or char in {".", ","}:
            token += char
        else:
            value = _number(token)
            if value is not None:
                values.append(value)
            token = ""
    value = _number(token)
    if value is not None:
        values.append(value)
    if len(values) >= 2:
        return values[0], values[1]
    if len(values) == 1:
        return values[0], values[0]
    return low, high


def _rr_label(value: float) -> str:
    if value >= 2:
        return "Attractive"
    if value >= 1.5:
        return "Acceptable"
    return "Not favorable"


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("$", "").replace(",", "").replace("R", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None
