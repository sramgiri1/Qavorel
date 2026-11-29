"""Resolve user ticker or company-name input into a provider symbol."""

from __future__ import annotations

import re
from typing import Any

from .ticker_analysis_types import TickerResolution


KNOWN_COMPANIES: dict[str, dict[str, str]] = {
    "apple": {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Information Technology", "industry": "Consumer Electronics"},
    "apple inc": {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Information Technology", "industry": "Consumer Electronics"},
    "microsoft": {"symbol": "MSFT", "name": "Microsoft Corporation", "sector": "Information Technology", "industry": "Software"},
    "nvidia": {"symbol": "NVDA", "name": "NVIDIA Corporation", "sector": "Information Technology", "industry": "Semiconductors"},
    "tesla": {"symbol": "TSLA", "name": "Tesla, Inc.", "sector": "Consumer Discretionary", "industry": "Auto Manufacturers"},
    "amazon": {"symbol": "AMZN", "name": "Amazon.com, Inc.", "sector": "Consumer Discretionary", "industry": "Internet Retail"},
    "meta": {"symbol": "META", "name": "Meta Platforms, Inc.", "sector": "Communication Services", "industry": "Internet Content"},
    "alphabet": {"symbol": "GOOGL", "name": "Alphabet Inc.", "sector": "Communication Services", "industry": "Internet Content"},
    "google": {"symbol": "GOOGL", "name": "Alphabet Inc.", "sector": "Communication Services", "industry": "Internet Content"},
}


def resolve_ticker(input_text: str) -> TickerResolution:
    raw = str(input_text or "").strip()
    if not raw:
        return TickerResolution(input_text=raw, errors=["ticker input is required"])
    normalized = raw.strip()
    lookup = re.sub(r"\s+", " ", normalized).lower()
    if lookup in KNOWN_COMPANIES:
        item = KNOWN_COMPANIES[lookup]
        return TickerResolution(
            input_text=raw,
            resolved_symbol=item["symbol"],
            company_name=item["name"],
            sector=item.get("sector", "Unknown"),
            industry=item.get("industry", "Unknown"),
            confidence=0.98,
        )
    if _looks_like_ticker(normalized):
        display = normalized.upper().replace("/", ".")
        provider_symbol = display.replace(".", "-")
        warnings = []
        if provider_symbol != display:
            warnings.append(f"Normalized class ticker {display} to provider symbol {provider_symbol}.")
        return TickerResolution(
            input_text=raw,
            resolved_symbol=provider_symbol,
            company_name=display,
            confidence=0.82,
            warnings=warnings,
        )
    return TickerResolution(
        input_text=raw,
        confidence=0.0,
        alternate_matches=[{"symbol": item["symbol"], "company_name": item["name"]} for key, item in KNOWN_COMPANIES.items() if lookup in key][:5],
        errors=["Input did not resolve confidently to a ticker. Use a ticker symbol or a less ambiguous company name."],
    )


def merge_provider_identity(resolution: TickerResolution, info: dict[str, Any]) -> TickerResolution:
    if not isinstance(info, dict):
        return resolution
    resolution.company_name = str(info.get("longName") or info.get("shortName") or resolution.company_name or resolution.resolved_symbol)
    resolution.exchange = str(info.get("exchange") or info.get("fullExchangeName") or resolution.exchange or "")
    resolution.currency = str(info.get("currency") or resolution.currency or "USD")
    resolution.country = str(info.get("country") or resolution.country or "")
    resolution.sector = str(info.get("sector") or resolution.sector or "Unknown")
    resolution.industry = str(info.get("industry") or resolution.industry or "Unknown")
    quote_type = str(info.get("quoteType") or "").lower()
    if quote_type:
        resolution.asset_type = "etf" if quote_type == "etf" else quote_type
    if resolution.company_name and resolution.company_name != resolution.resolved_symbol:
        resolution.confidence = max(resolution.confidence, 0.9)
    return resolution


def _looks_like_ticker(value: str) -> bool:
    text = value.strip()
    if not text or len(text) > 12 or " " in text:
        return False
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9.\-/]*", text))
