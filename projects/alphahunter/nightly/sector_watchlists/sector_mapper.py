"""Map raw sectors, industries, tailwinds, and catalysts into review groups."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ..config import resolve_path


SECTOR_GROUPS = [
    "AI / Datacenter",
    "Semiconductors",
    "Semiconductor Equipment",
    "Cybersecurity",
    "Energy / Grid",
    "Defense / Aerospace",
    "Industrial Infrastructure",
    "Healthcare Tech",
    "Fintech / Software",
    "Consumer / Other Growth",
    "Other / Unknown",
]

KEYWORDS = {
    "AI / Datacenter": [" ai ", "artificial intelligence", "data center", "datacenter", "hyperscaler", "gpu", "accelerated computing", "optical", "cooling", "power infrastructure"],
    "Semiconductor Equipment": ["semiconductor equipment", "wafer", "etch", "deposition", "lithography", "metrology"],
    "Semiconductors": ["semiconductor", "chip", "analog", "integrated circuit", "processor"],
    "Cybersecurity": ["cybersecurity", "security", "identity", "endpoint", "zero trust", "cloud security"],
    "Energy / Grid": ["energy", "grid", "utility", "power", "solar", "renewable", "electrical"],
    "Defense / Aerospace": ["defense", "aerospace", "dod", "military", "unmanned", "drone"],
    "Industrial Infrastructure": ["industrial", "infrastructure", "construction", "engineering", "automation", "manufacturing"],
    "Healthcare Tech": ["healthcare", "medical", "diagnostic", "biotech", "fda", "clinical"],
    "Fintech / Software": ["fintech", "software", "cloud", "payments", "saas", "application"],
    "Consumer / Other Growth": ["consumer", "retail", "ecommerce", "streaming", "entertainment", "restaurant"],
}


def load_sector_overrides(path_value: str | Path | None) -> dict[str, dict[str, str]]:
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        return {
            str(row.get("ticker") or "").strip().upper(): {
                "sector_group": str(row.get("sector_group") or "").strip(),
                "notes": str(row.get("notes") or "").strip(),
            }
            for row in csv.DictReader(handle)
            if row.get("ticker") and row.get("sector_group")
        }


def map_sector_group(record: dict[str, Any], catalysts: list[dict[str, Any]] | None = None, overrides: dict[str, dict[str, str]] | None = None) -> str:
    ticker = str(record.get("ticker") or "").strip().upper()
    override = (overrides or {}).get(ticker)
    if override and override.get("sector_group") in SECTOR_GROUPS:
        return str(override["sector_group"])
    text_parts = [
        record.get("ticker"),
        record.get("sector"),
        record.get("raw_sector"),
        record.get("industry"),
        record.get("tailwind_category"),
        record.get("company_name"),
        " ".join(str(item) for item in record.get("positive_drivers", []) if item) if isinstance(record.get("positive_drivers"), list) else "",
        " ".join(str(item) for item in record.get("risk_flags", []) if item) if isinstance(record.get("risk_flags"), list) else "",
    ]
    for catalyst in catalysts or []:
        if isinstance(catalyst, dict):
            text_parts.extend([catalyst.get("category"), catalyst.get("title"), catalyst.get("summary")])
    text = f" {' '.join(str(part or '') for part in text_parts).lower()} "
    for group in SECTOR_GROUPS:
        if group == "Other / Unknown":
            continue
        if any(keyword in text for keyword in KEYWORDS[group]):
            return group
    return "Other / Unknown"
