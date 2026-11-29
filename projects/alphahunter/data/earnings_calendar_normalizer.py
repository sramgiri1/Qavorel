"""Normalize earnings-calendar provider payloads."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any

from .earnings_calendar_types import EarningsEvent, ReportTime


def normalize_report_time(value: Any) -> ReportTime:
    text = str(value or "").strip().lower()
    if not text:
        return "unknown"
    if any(marker in text for marker in ("pre-market", "premarket", "before market", "before open", "bmo", "amc: false")):
        return "premarket"
    if any(marker in text for marker in ("after-hours", "after hours", "after market", "after close", "post-market", "amc")):
        return "afterhours"
    return "unknown"


def normalize_nasdaq_events(payload: Any, target_date: date, *, source_url: str | None = None) -> list[EarningsEvent]:
    rows = _extract_rows(payload)
    events: list[EarningsEvent] = []
    fetched_at = datetime.now(timezone.utc)
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = _first_text(row, "symbol", "ticker", "Symbol", "Ticker")
        company = _first_text(row, "name", "companyName", "company_name", "company", "Name")
        if not ticker:
            continue
        report_date = _parse_date(_first_text(row, "reportDate", "report_date", "date", "Earnings Date")) or target_date
        raw_time = _first_text(row, "time", "reportTime", "report_time", "timeOfDay", "Time")
        eps = _number(_first_text(row, "epsForecast", "eps_estimate", "epsEstimate", "consensusEPS", "estimate"))
        revenue = _number(_first_text(row, "revenueForecast", "revenue_estimate", "revenueEstimate", "consensusRevenue"))
        event = EarningsEvent(
            ticker=_clean_ticker(ticker),
            company_name=company or _clean_ticker(ticker),
            report_date=report_date,
            report_time=normalize_report_time(raw_time),
            eps_estimate=eps,
            revenue_estimate=revenue,
            source="nasdaq",
            raw_report_time=raw_time or None,
            source_confidence="confirmed" if raw_time else "estimated",
            fetched_at=fetched_at,
            source_url=source_url,
            exchange=_first_text(row, "exchange", "Exchange"),
            market_cap=_number(_first_text(row, "marketCap", "market_cap")),
            last_price=_number(_first_text(row, "lastSalePrice", "last_price", "lastSale")),
        )
        events.append(event)
    return _dedupe(events)


def normalize_fmp_events(payload: Any, target_date: date, *, source_url: str | None = None) -> list[EarningsEvent]:
    rows = payload if isinstance(payload, list) else _extract_rows(payload)
    events: list[EarningsEvent] = []
    fetched_at = datetime.now(timezone.utc)
    for row in rows:
        if not isinstance(row, dict):
            continue
        ticker = _first_text(row, "symbol", "ticker")
        if not ticker:
            continue
        report_date = _parse_date(_first_text(row, "date", "reportDate")) or target_date
        raw_time = _first_text(row, "time", "reportTime")
        events.append(
            EarningsEvent(
                ticker=_clean_ticker(ticker),
                company_name=_first_text(row, "companyName", "company", "name") or _clean_ticker(ticker),
                report_date=report_date,
                report_time=normalize_report_time(raw_time),
                eps_estimate=_number(_first_text(row, "epsEstimated", "epsEstimate", "eps_estimate")),
                revenue_estimate=_number(_first_text(row, "revenueEstimated", "revenueEstimate", "revenue_estimate")),
                source="fmp",
                raw_report_time=raw_time or None,
                source_confidence="confirmed" if raw_time else "unknown",
                fetched_at=fetched_at,
                source_url=source_url,
            )
        )
    return _dedupe(events)


def event_from_dict(payload: dict[str, Any]) -> EarningsEvent:
    return EarningsEvent.from_dict(payload)


def _extract_rows(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("rows", "data", "earnings", "calendar"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            nested = _extract_rows(value)
            if nested:
                return nested
    return []


def _first_text(row: dict[str, Any], *keys: str) -> str:
    lowered = {str(key).lower(): value for key, value in row.items()}
    for key in keys:
        value = row.get(key)
        if value in (None, ""):
            value = lowered.get(key.lower())
        if value not in (None, ""):
            return _strip_html(str(value)).strip()
    return ""


def _strip_html(value: str) -> str:
    return re.sub(r"<[^>]+>", "", value).replace("&nbsp;", " ").strip()


def _clean_ticker(value: str) -> str:
    return value.strip().upper().replace("/", ".")


def _parse_date(value: str) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _number(value: Any) -> float | None:
    text = str(value or "").replace("$", "").replace(",", "").strip()
    if text in {"", "-", "--", "N/A", "n/a"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return None if number != number else number


def _dedupe(events: list[EarningsEvent]) -> list[EarningsEvent]:
    seen: set[str] = set()
    output: list[EarningsEvent] = []
    for event in events:
        key = f"{event.ticker}:{event.report_date.isoformat()}:{event.report_time}"
        if key in seen:
            continue
        seen.add(key)
        output.append(event)
    output.sort(key=lambda item: item.ticker)
    return output

