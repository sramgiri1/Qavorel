"""Sector to ETF mapping used for regime context."""

from __future__ import annotations

from typing import Any


DEFAULT_SECTOR_ETF_MAP: dict[str, str] = {
    "Information Technology": "XLK",
    "Technology": "XLK",
    "Communication Services": "XLC",
    "Communications": "XLC",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Health Care": "XLV",
    "Healthcare": "XLV",
    "Financials": "XLF",
    "Industrials": "XLI",
    "Energy": "XLE",
    "Utilities": "XLU",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Semiconductors": "SMH",
    "Biotechnology": "XBI",
    "Retail": "XRT",
    "Regional Banks": "KRE",
    "Homebuilders": "XHB",
    "Software": "IGV",
    "Cybersecurity": "CIBR",
}


def normalize_sector_name(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "unknown", "n/a", "na"}:
        return "Unknown"
    for known in DEFAULT_SECTOR_ETF_MAP:
        if text.lower() == known.lower():
            return known
    return text


def sector_etf_for(sector_name: Any) -> str:
    sector = normalize_sector_name(sector_name)
    return DEFAULT_SECTOR_ETF_MAP.get(sector, "SPY")


def sector_from_candidate(row: dict[str, Any]) -> str:
    for key in ("sector_name", "sector", "gics_sector", "industry_group", "theme"):
        value = normalize_sector_name(row.get(key))
        if value != "Unknown":
            return value
    return "Unknown"
