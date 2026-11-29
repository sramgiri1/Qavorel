"""Provider source adapters for earnings-calendar mode."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import date
from typing import Any, Callable, Optional, Tuple

from projects.alphahunter.nightly.providers.fmp_client import FMPClient

from .earnings_calendar_normalizer import normalize_fmp_events, normalize_nasdaq_events
from .earnings_calendar_types import EarningsSourceResult

HttpGet = Callable[[str, dict[str, str], int], Tuple[Optional[int], str, Optional[str]]]

NASDAQ_EARNINGS_URL = "https://api.nasdaq.com/api/calendar/earnings"


def fetch_nasdaq_earnings(
    target_date: date,
    *,
    timeout: int = 20,
    http_get: HttpGet | None = None,
) -> EarningsSourceResult:
    url = f"{NASDAQ_EARNINGS_URL}?{urllib.parse.urlencode({'date': target_date.isoformat()})}"
    headers = {
        "Accept": "application/json,text/plain,*/*",
        "User-Agent": "Mozilla/5.0 Qavorel/1.0 earnings-calendar",
        "Origin": "https://www.nasdaq.com",
        "Referer": "https://www.nasdaq.com/market-activity/earnings",
    }
    getter = http_get or _default_http_get
    try:
        status, raw_text, content_type = getter(url, headers, timeout)
        payload = json.loads(raw_text)
        events = normalize_nasdaq_events(payload, target_date, source_url=url)
        return EarningsSourceResult(
            source="nasdaq",
            success=bool(events),
            events=events,
            raw_payload=payload,
            source_url=url,
            http_status=status,
            content_type=content_type,
            warnings=[] if events else ["Nasdaq response contained no normalized earnings rows."],
        )
    except Exception as exc:
        return EarningsSourceResult(
            source="nasdaq",
            success=False,
            source_url=url,
            errors=[f"{type(exc).__name__}: {exc}"],
        )


def fetch_fmp_earnings(
    target_date: date,
    *,
    provider_config: dict[str, Any] | None = None,
    api_key: str | None = None,
) -> EarningsSourceResult:
    client = FMPClient(provider_config or {}, api_key=api_key)
    response = client.get_earnings_calendar_for_date(target_date.isoformat(), target_date.isoformat())
    source_url = client.build_fmp_url("earnings_calendar", {"from": target_date.isoformat(), "to": target_date.isoformat()}, redacted=True)
    if not response.success:
        return EarningsSourceResult(
            source="fmp",
            success=False,
            raw_payload=response.to_dict(),
            source_url=source_url,
            http_status=response.status_code,
            errors=[response.error_message_sanitized or response.error_type or "FMP earnings calendar failed."],
            warnings=response.warnings,
        )
    events = normalize_fmp_events(response.data, target_date, source_url=source_url)
    return EarningsSourceResult(
        source="fmp",
        success=bool(events),
        events=events,
        raw_payload=response.data,
        source_url=source_url,
        http_status=response.status_code,
        warnings=[] if events else ["FMP response contained no normalized earnings rows."],
    )


def _default_http_get(url: str, headers: dict[str, str], timeout: int) -> tuple[int | None, str, str | None]:
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        status = getattr(response, "status", None) or getattr(response, "code", None)
        content_type = response.headers.get("Content-Type") if getattr(response, "headers", None) else None
        raw = response.read().decode("utf-8", errors="replace")
    return status, raw, content_type
