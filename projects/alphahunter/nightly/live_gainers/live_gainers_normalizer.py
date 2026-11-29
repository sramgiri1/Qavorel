"""Normalize provider gainer rows into Qavorel records."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .live_gainers_types import LiveGainerCandidate


def normalize_gainer_row(row: dict[str, Any], *, sp500_members: dict[str, dict[str, Any]], provider_source: str, freshness_status: str = "live") -> LiveGainerCandidate | None:
    ticker = _ticker(row)
    if not ticker:
        return None
    sp500_meta = sp500_members.get(ticker, {})
    current = _number(
        row.get("regularMarketPrice")
        or row.get("price")
        or row.get("current_price")
        or row.get("lastPrice")
        or row.get("lastsale")
    )
    previous = _number(row.get("regularMarketPreviousClose") or row.get("previousClose") or row.get("previous_close"))
    change = _number(row.get("regularMarketChange") or row.get("change"))
    percent = _number(row.get("regularMarketChangePercent") or row.get("percent_change") or row.get("changesPercentage"))
    if percent is not None and abs(percent) <= 1 and "%" not in str(row.get("regularMarketChangePercent", "")):
        percent *= 100.0
    if percent is None and current is not None and previous not in {None, 0}:
        percent = (current - previous) / previous * 100.0
    if change is None and current is not None and previous is not None:
        change = current - previous
    volume = _number(row.get("regularMarketVolume") or row.get("volume"))
    average_volume = _number(row.get("averageDailyVolume3Month") or row.get("averageVolume") or row.get("average_volume"))
    relative_volume = (volume / average_volume) if volume is not None and average_volume and average_volume > 0 else _number(row.get("relative_volume"))
    dollar_volume = _number(row.get("dollar_volume")) or (current * volume if current is not None and volume is not None else None)
    open_price = _number(row.get("regularMarketOpen") or row.get("open") or row.get("open_price"))
    gap_percent = ((open_price - previous) / previous * 100.0) if open_price is not None and previous not in {None, 0} else _number(row.get("gap_percent"))
    high = _number(row.get("regularMarketDayHigh") or row.get("dayHigh") or row.get("intraday_high") or row.get("high"))
    low = _number(row.get("regularMarketDayLow") or row.get("dayLow") or row.get("intraday_low") or row.get("low"))
    company = str(row.get("shortName") or row.get("longName") or row.get("company_name") or row.get("name") or sp500_meta.get("company_name") or ticker)
    sector = str(row.get("sector") or sp500_meta.get("sector") or "Unknown")
    industry = str(row.get("industry") or sp500_meta.get("industry") or "")
    exchange = str(row.get("exchange") or row.get("fullExchangeName") or "")
    member = bool(sp500_meta)
    return LiveGainerCandidate(
        ticker=ticker,
        company_name=company,
        exchange=exchange,
        sector=sector,
        industry=industry,
        sp500_member=member,
        current_price=round(current, 2) if current is not None else None,
        previous_close=round(previous, 2) if previous is not None else None,
        change=round(change, 2) if change is not None else None,
        percent_change=round(percent, 2) if percent is not None else None,
        volume=volume,
        average_volume=average_volume,
        relative_volume=round(relative_volume, 2) if relative_volume is not None else None,
        dollar_volume=round(dollar_volume, 2) if dollar_volume is not None else None,
        intraday_high=round(high, 2) if high is not None else None,
        intraday_low=round(low, 2) if low is not None else None,
        open_price=round(open_price, 2) if open_price is not None else None,
        gap_percent=round(gap_percent, 2) if gap_percent is not None else None,
        catalyst_headline=str(row.get("catalyst_headline") or row.get("headline") or ""),
        catalyst_source=str(row.get("catalyst_source") or ""),
        provider_source=str(row.get("provider_source") or provider_source),
        provider_timestamp=str(row.get("provider_timestamp") or _utc_now()),
        freshness_status=freshness_status,
    )


def _ticker(row: dict[str, Any]) -> str:
    return str(row.get("symbol") or row.get("ticker") or "").strip().upper().replace(".", "-")


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
