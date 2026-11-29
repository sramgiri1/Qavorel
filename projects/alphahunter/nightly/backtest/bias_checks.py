"""Lightweight bias and data coverage checks for M11."""

from __future__ import annotations

from typing import Any


def run_bias_checks(candidates: list[dict[str, Any]], strategy_results: list[dict[str, Any]], config: dict[str, Any], benchmark_available: bool) -> list[str]:
    warnings: set[str] = {"potential_survivorship_bias"}
    if not candidates:
        warnings.add("limited_history")
    if not benchmark_available and config.get("benchmark", {}).get("enabled", True):
        warnings.add("benchmark_missing")
    if any(not candidate.get("selection_date") for candidate in candidates):
        warnings.add("missing_selection_date")
    if any(candidate.get("selection_price") is None for candidate in candidates):
        warnings.add("missing_selection_price")
    completed = sum(result.get("completed_candidate_count", 0) for result in strategy_results)
    if completed < int(config.get("sample_size", {}).get("minimum_completed_candidates", 10)):
        warnings.add("low_sample_size")
    if any(_pending_count(result) for result in strategy_results):
        warnings.add("pending_windows")
    if any(not candidate.get("data_quality") for candidate in candidates):
        warnings.add("missing_provider_data")
    return sorted(warnings)


def _pending_count(result: dict[str, Any]) -> int:
    return sum(int(window.get("pending_candidate_count") or 0) for window in result.get("windows", {}).values())
