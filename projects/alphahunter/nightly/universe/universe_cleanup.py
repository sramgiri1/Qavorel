"""Cleanup suggestions for M9 universe management."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


def build_cleanup_suggestions(config: dict[str, Any], exclusions: list[dict[str, Any]], enriched: list[dict[str, Any]], failures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    for exclusion in exclusions:
        suggestions.append({
            "ticker": exclusion.get("ticker"),
            "reason": exclusion.get("reason"),
            "reason_code": exclusion.get("reason_code"),
            "evidence": exclusion.get("evidence", {}),
            "severity": exclusion.get("severity", "warning"),
            "suggested_action": exclusion.get("suggested_action", "review"),
            "source": "m9_filters",
        })
    for failure in failures:
        suggestions.append({
            "ticker": failure.get("ticker"),
            "reason": "Provider enrichment failed for ticker.",
            "reason_code": "provider_error",
            "evidence": failure,
            "severity": "hard",
            "suggested_action": "remove_candidate",
            "source": "m9_enrichment",
        })
    if config.get("cleanup", {}).get("use_calibration_suggestions", True):
        suggestions.extend(_load_calibration_suggestions(config))
    return _dedupe_suggestions(suggestions)


def _load_calibration_suggestions(config: dict[str, Any]) -> list[dict[str, Any]]:
    path_value = config.get("input_files", {}).get("calibration_universe_suggestions_json")
    if not path_value:
        return []
    path = resolve_path(path_value)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    rows = payload if isinstance(payload, list) else payload.get("suggestions", []) if isinstance(payload, dict) else []
    output = []
    for row in rows:
        ticker = row.get("ticker")
        if ticker:
            output.append({
                "ticker": ticker,
                "reason": row.get("reason", "Calibration suggested review."),
                "reason_code": row.get("reason_code", "calibration_review"),
                "evidence": row.get("evidence", {}),
                "severity": row.get("severity", "warning"),
                "suggested_action": row.get("suggested_action", "review"),
                "source": "m5_calibration",
            })
    return output


def _dedupe_suggestions(suggestions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    output = []
    for suggestion in suggestions:
        key = (suggestion.get("ticker"), suggestion.get("reason_code"), suggestion.get("source"))
        if key not in seen:
            seen.add(key)
            output.append(suggestion)
    return output

