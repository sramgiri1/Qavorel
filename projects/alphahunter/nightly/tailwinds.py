"""Deterministic tailwind matching for the nightly scanner MVP."""

from __future__ import annotations

from typing import Any

TAILWIND_KEYWORDS = {
    "ai_infrastructure": ["artificial intelligence", "ai infrastructure", "machine learning", "accelerated computing", "gpu"],
    "datacenter": ["data center", "datacenter", "cloud infrastructure", "networking infrastructure", "optical networking", "power infrastructure", "cooling"],
    "semiconductors": ["semiconductor", "chip", "memory", "storage", "foundry", "processor"],
    "semiconductor_equipment": ["semiconductor equipment", "wafer", "lithography", "process control", "metrology"],
    "cybersecurity": ["cybersecurity", "identity security", "cloud security", "endpoint security", "network security"],
    "energy_infrastructure": ["grid", "electrical equipment", "power management", "energy storage", "transmission", "renewable infrastructure"],
    "defense_technology": ["defense", "aerospace", "drone", "unmanned", "missile", "radar"],
    "robotics": ["robotics", "automation", "autonomous systems", "factory automation"],
    "healthcare_ai": ["healthcare ai", "medical ai", "clinical ai", "diagnostic software", "precision medicine"],
    "cloud_infrastructure": ["cloud infrastructure", "cloud platform", "database", "observability", "data infrastructure"],
    "industrial_automation": ["industrial automation", "factory automation", "controls", "sensors", "motion control"],
}


def match_tailwind(info: dict[str, Any]) -> dict[str, Any]:
    sector = str(info.get("sector") or "")
    industry = str(info.get("industry") or "")
    description = str(info.get("description") or info.get("longBusinessSummary") or "")
    haystack = f"{sector} {industry} {description}".lower()
    matched = []
    for category, keywords in TAILWIND_KEYWORDS.items():
        hits = [keyword for keyword in keywords if keyword in haystack]
        if hits:
            matched.append((category, hits))
    if not matched:
        if any(word in haystack for word in ["technology", "software", "industrial", "healthcare"]):
            return {"category": "none_or_unknown", "score": 3, "strength": "weak", "matched_keywords": [], "source_fields": ["sector", "industry", "description"]}
        return {"category": "none_or_unknown", "score": 0, "strength": "none", "matched_keywords": [], "source_fields": ["sector", "industry", "description"]}
    category, keywords = max(matched, key=lambda item: len(item[1]))
    strength = "strong" if len(keywords) >= 2 else "moderate"
    score = 10 if strength == "strong" else 6
    return {"category": category, "score": score, "strength": strength, "matched_keywords": keywords, "source_fields": ["sector", "industry", "description"]}

