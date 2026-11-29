"""Extract external technical levels from ticker news text."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ExtractedExternalLevel:
    level_type: str
    price: float
    source: str = "unavailable"
    headline: str = ""
    published_at: str | None = None
    confidence: float = 0.8
    used_in_setup: bool = False
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("trendline_entry", re.compile(r"trendline\s+(?:entry|buy\s+point|buy\s+zone)\s+(?:at|of|near)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("double_bottom_buy_point", re.compile(r"double[- ]bottom\s+buy\s+point\s+(?:at|of|near)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("buy_point", re.compile(r"(?:buy\s+point|pivot)\s+(?:at|of|near)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("breakout", re.compile(r"breakout\s+(?:above|over)\s+\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("support", re.compile(r"support\s+(?:at|near|around)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("resistance", re.compile(r"resistance\s+(?:at|near|around)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("stop", re.compile(r"stop\s+(?:below|under|at)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
    ("price_target", re.compile(r"price\s+target\s+(?:to|at|of)?\s*\$?([0-9]+(?:\.[0-9]+)?)", re.I)),
]


def extract_external_levels(news: dict[str, Any]) -> list[dict[str, Any]]:
    headlines = news.get("headlines") or news.get("top_headlines") or []
    extracted: list[ExtractedExternalLevel] = []
    seen: set[tuple[str, float, str]] = set()
    for item in headlines:
        if not isinstance(item, dict):
            continue
        headline = str(item.get("headline") or item.get("title") or "").strip()
        if not headline:
            continue
        body = " ".join(str(item.get(key) or "") for key in ("headline", "title", "summary", "description"))
        for level_type, pattern in PATTERNS:
            for match in pattern.finditer(body):
                price = _num(match.group(1))
                if price is None:
                    continue
                key = (level_type, price, headline)
                if key in seen:
                    continue
                seen.add(key)
                extracted.append(
                    ExtractedExternalLevel(
                        level_type=level_type,
                        price=round(price, 2),
                        source=str(item.get("source") or item.get("provider") or "news"),
                        headline=headline,
                        published_at=item.get("published_at"),
                        confidence=0.9 if "investor's business daily" in body.lower() or "ibd" in body.lower() else 0.8,
                    )
                )
    return [item.to_dict() for item in extracted]


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
