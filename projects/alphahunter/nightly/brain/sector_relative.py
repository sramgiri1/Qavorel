"""Sector-relative ranking for nightly candidates."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .ranking import percentile_from_rank


def add_sector_relative_fields(candidates: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    section = config.get("sector_relative", {})
    minimum_peers = int(section.get("minimum_sector_peer_count", 3))
    fallback = bool(section.get("fallback_to_overall_percentile", True))
    overall = _rank_group(candidates)
    by_sector: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        sector = _sector(candidate)
        if sector:
            by_sector[sector].append(candidate)

    sector_ranks = {sector: _rank_group(group) for sector, group in by_sector.items()}
    for candidate in candidates:
        sector = _sector(candidate)
        fields = candidate.setdefault("brain_v2", {})
        if sector and len(by_sector[sector]) >= minimum_peers:
            rank_data = sector_ranks[sector][candidate["ticker"]]
            note = f"ranked within {sector}"
        elif fallback and candidate["ticker"] in overall:
            rank_data = overall[candidate["ticker"]]
            note = "used overall percentile because sector peer count was too small or missing"
        else:
            rank_data = {"rank": None, "percentile": None, "peer_count": 0, "score": 5.0}
            note = "neutral score because sector ranking was unavailable"
        fields.update({
            "sector_rank": rank_data["rank"],
            "sector_percentile": rank_data["percentile"],
            "sector_peer_count": rank_data["peer_count"],
            "sector_relative_score": rank_data["score"],
            "sector_relative_note": note,
        })
    return candidates


def sector_relative_points(percentile: float | None) -> float:
    if percentile is None:
        return 5.0
    if percentile >= 0.90:
        return 15.0
    if percentile >= 0.75:
        return 11.0
    if percentile >= 0.50:
        return 6.0
    return 2.0


def _rank_group(candidates: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ranked = sorted(candidates, key=lambda item: item.get("score", 0), reverse=True)
    output = {}
    count = len(ranked)
    for index, candidate in enumerate(ranked, start=1):
        percentile = percentile_from_rank(index, count)
        output[candidate["ticker"]] = {
            "rank": index,
            "percentile": percentile,
            "peer_count": count,
            "score": sector_relative_points(percentile),
        }
    return output


def _sector(candidate: dict[str, Any]) -> str:
    value = candidate.get("signals", {}).get("sector") or candidate.get("signals", {}).get("industry")
    return str(value).strip() if value else ""

