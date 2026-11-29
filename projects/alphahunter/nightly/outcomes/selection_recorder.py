"""Record current Top 25 scanner candidates as tracked selections."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .outcome_types import CandidateSelection


def load_current_candidates(config: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = config.get("input_files", {})
    for key in ["brain_v2_top_25_json", "top_25_json"]:
        path_value = inputs.get(key)
        if not path_value:
            continue
        path = resolve_path(path_value)
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, list):
                return payload
    return []


def load_candidate_diagnostics(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    path_value = config.get("input_files", {}).get("candidate_diagnostics_json")
    if not path_value:
        return {}
    path = resolve_path(path_value)
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {item.get("ticker"): item for item in payload if isinstance(item, dict) and item.get("ticker")}


def record_selections(candidates: list[dict[str, Any]], diagnostics_by_ticker: dict[str, dict[str, Any]], config: dict[str, Any], generated_at: str) -> list[dict[str, Any]]:
    track_n = int(config.get("selection", {}).get("track_top_n", 25))
    selection_date = generated_at[:10]
    source_path = str(resolve_path(config.get("input_files", {}).get("latest_report_json", "")))
    selections = []
    for rank, candidate in enumerate(candidates[:track_n], start=1):
        ticker = candidate.get("ticker", "")
        signals = candidate.get("signals", {})
        brain = candidate.get("brain_v2", {})
        diagnostics = diagnostics_by_ticker.get(ticker, {})
        selection = CandidateSelection(
            selection_id=f"{ticker}_{selection_date}_{rank:02d}",
            ticker=ticker,
            company_name=candidate.get("company_name") or ticker,
            selection_date=selection_date,
            selection_timestamp=generated_at,
            selection_rank=rank,
            brain_v2_score=_number(brain.get("brain_v2_score")),
            base_score=_number(candidate.get("score")),
            confidence=_number(candidate.get("confidence")),
            quality_status=diagnostics.get("quality_status") or "unknown",
            sector=signals.get("sector"),
            industry=signals.get("industry"),
            tailwind_category=(candidate.get("tailwind") or {}).get("category", "none_or_unknown"),
            risk_flags=list(candidate.get("risk_flags") or []),
            missing_data=list(candidate.get("missing_data") or []),
            positive_drivers=list(brain.get("positive_drivers") or _positive_drivers(candidate)),
            negative_drivers=list(brain.get("negative_drivers") or []),
            provider_quality_band=signals.get("provider_quality_band"),
            source_report_path=source_path,
            selection_price=_number(signals.get("latest_price")),
            selection_price_date=signals.get("latest_price_date") or selection_date,
            selection_price_provider=signals.get("primary_provider") or "scanner",
            notes=_notes(candidate, diagnostics),
        )
        selections.append(selection.to_dict())
    return selections


def current_rank_map(candidates: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {candidate.get("ticker"): {"rank": index, "candidate": candidate} for index, candidate in enumerate(candidates, start=1)}


def _positive_drivers(candidate: dict[str, Any]) -> list[str]:
    drivers = []
    signals = candidate.get("signals", {})
    if signals.get("price_above_50dma"):
        drivers.append("price_above_50dma")
    if signals.get("price_above_200dma"):
        drivers.append("price_above_200dma")
    if (candidate.get("tailwind") or {}).get("category") not in {None, "none_or_unknown"}:
        drivers.append(f"tailwind_{candidate['tailwind']['category']}")
    return drivers


def _notes(candidate: dict[str, Any], diagnostics: dict[str, Any]) -> list[str]:
    notes = []
    if not candidate.get("signals", {}).get("latest_price"):
        notes.append("selection price unavailable in scanner output")
    if not diagnostics:
        notes.append("candidate diagnostics unavailable")
    return notes


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None
