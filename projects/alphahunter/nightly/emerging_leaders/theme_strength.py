"""Theme mapping and local theme-strength scoring."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from ..config import resolve_path


THEME_OVERRIDE_CONFIG = "projects/alphahunter/nightly/config/theme_mapping_overrides.example.json"
DEFAULT_TICKER_OVERRIDES = {
    "BWA": "Auto Components / Mobility",
    "SMCI": "AI Infrastructure / Datacenter Hardware",
    "FSLR": "Solar / Clean Energy",
}

THEME_KEYWORDS = [
    ("AI Infrastructure / Datacenter Hardware", ("super micro", "server", "datacenter hardware", "data center hardware", "rack-scale", "ai infrastructure")),
    ("Auto Components / Mobility", ("borgwarner", "auto component", "automotive", "mobility", "ev drivetrain")),
    ("Solar / Clean Energy", ("first solar", "solar", "clean energy", "photovoltaic")),
    ("AI / Datacenter", ("ai", "artificial intelligence", "datacenter", "data center", "accelerator", "gpu", "cloud")),
    ("Semiconductors", ("semiconductor", "chip", "gpu", "processor", "microchip")),
    ("Semiconductor Equipment", ("semiconductor equipment", "wafer", "lithography", "metrology")),
    ("Power Infrastructure", ("power", "electrical", "grid", "utility infrastructure")),
    ("Energy / Grid", ("energy", "oil", "gas", "solar", "renewable", "grid")),
    ("Cybersecurity", ("cyber", "security", "firewall", "identity")),
    ("Cloud Software", ("software", "cloud", "saas", "database")),
    ("Defense / Aerospace", ("defense", "aerospace", "missile", "aviation")),
    ("Industrial Automation", ("automation", "industrial", "robotics", "machinery")),
    ("Healthcare Platforms", ("health", "pharma", "medical", "biotech")),
    ("Financial Infrastructure", ("financial", "payment", "exchange", "bank", "insurance")),
    ("Consumer Platforms", ("consumer", "retail", "platform", "marketplace")),
    ("Materials / Resources", ("materials", "chemical", "steel", "mining", "copper")),
]


def map_theme(row: dict[str, Any]) -> str:
    ticker = str(row.get("ticker") or "").upper()
    overrides = _ticker_overrides()
    if ticker in overrides:
        return overrides[ticker]
    text = " ".join(str(row.get(key) or "") for key in ("ticker", "company_name", "sector", "industry", "theme")).lower()
    for theme, keywords in THEME_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return theme
    sector = str(row.get("sector") or "")
    if sector == "Information Technology":
        return "Cloud Software"
    if sector == "Energy":
        return "Energy / Grid"
    if sector == "Industrials":
        return "Industrial Automation"
    if sector == "Health Care":
        return "Healthcare Platforms"
    if sector == "Financials":
        return "Financial Infrastructure"
    if sector == "Materials":
        return "Materials / Resources"
    return "Unknown / Other"


def _ticker_overrides() -> dict[str, str]:
    overrides = dict(DEFAULT_TICKER_OVERRIDES)
    path = resolve_path(THEME_OVERRIDE_CONFIG)
    if not path.exists():
        return overrides
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return overrides
    user_overrides = payload.get("ticker_overrides", payload) if isinstance(payload, dict) else {}
    if isinstance(user_overrides, dict):
        for ticker, theme in user_overrides.items():
            if ticker and theme:
                overrides[str(ticker).upper()] = str(theme)
    return overrides


def theme_strength(row: dict[str, Any], theme_counts: Counter[str], technical_score: float | None, catalyst_count: int = 0) -> dict[str, Any]:
    theme = map_theme(row)
    breadth_score = min(100.0, 35.0 + theme_counts.get(theme, 0) * 8.0)
    technical = technical_score if technical_score is not None else row.get("technical_volume_score")
    try:
        technical_value = float(technical)
    except (TypeError, ValueError):
        technical_value = 45.0
    catalyst_score = min(100.0, 45.0 + catalyst_count * 12.0) if catalyst_count else 45.0
    score = breadth_score * 0.45 + technical_value * 0.40 + catalyst_score * 0.15
    bullets = [
        f"Theme mapped to {theme}.",
        f"{theme_counts.get(theme, 0)} locally available candidate(s) share this theme.",
    ]
    if catalyst_count:
        bullets.append(f"{catalyst_count} saved catalyst record(s) mention this ticker or theme.")
    else:
        bullets.append("Catalyst data unavailable or not material in saved outputs.")
    return {"theme": theme, "theme_strength_score": round(score, 2), "theme_bullets": bullets}


def catalyst_count_for(row: dict[str, Any], catalysts: list[dict[str, Any]]) -> int:
    ticker = str(row.get("ticker") or "").upper()
    theme = map_theme(row).lower()
    count = 0
    for item in catalysts:
        if not isinstance(item, dict):
            continue
        text = " ".join(str(item.get(key) or "") for key in ("ticker", "title", "summary", "category", "theme")).lower()
        if ticker and str(item.get("ticker") or "").upper() == ticker:
            count += 1
        elif theme != "unknown / other" and theme in text:
            count += 1
    return count
