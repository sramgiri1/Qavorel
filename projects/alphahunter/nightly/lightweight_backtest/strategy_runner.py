"""Apply lightweight backtest strategies to historical candidate cohorts."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .benchmark import BenchmarkProvider
from .forward_returns import calculate_forward_returns
from .metrics import average_confidence, average_score, risk_flag_summary, sector_summary, summarize_window
from .strategy_rules import apply_strategy, strategy_definitions


def run_strategies(candidates: list[dict[str, Any]], config: dict[str, Any], benchmark_provider: BenchmarkProvider | None = None) -> list[dict[str, Any]]:
    cohorts = _group_by_date(candidates)
    windows = config.get("windows", {})
    minimum = int(config.get("sample_size", {}).get("minimum_completed_candidates", 10))
    results = []
    for definition in strategy_definitions(config):
        selections: list[dict[str, Any]] = []
        warnings: list[str] = []
        for selection_date, cohort_candidates in cohorts.items():
            selected, strategy_warnings = apply_strategy(cohort_candidates, definition, config)
            warnings.extend(strategy_warnings)
            for rank, candidate in enumerate(selected, start=1):
                selections.append({"strategy_name": definition.strategy_name, "selected_rank": rank, "selection_date": selection_date, "candidate": candidate})
        forward_returns: list[dict[str, Any]] = []
        for selection in selections:
            forward_returns.extend(calculate_forward_returns(selection, windows, benchmark_provider, config))
        window_results = {
            name: summarize_window(name, int(days), forward_returns, selections, minimum)
            for name, days in windows.items()
        }
        completed_count = sum(1 for item in forward_returns if item.get("status") == "complete")
        results.append({
            "strategy_name": definition.strategy_name,
            "description": definition.description,
            "selected_candidate_count": len(selections),
            "completed_candidate_count": completed_count,
            "cohort_count": len(cohorts),
            "windows": window_results,
            "average_score": average_score(selections),
            "average_confidence": average_confidence(selections),
            "risk_flag_summary": risk_flag_summary(selections),
            "sector_summary": sector_summary(selections),
            "selections": selections,
            "forward_returns": forward_returns,
            "warnings": sorted(set(warnings)),
            "errors": [],
        })
    return results


def _group_by_date(candidates: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        grouped[str(candidate.get("selection_date"))].append(candidate)
    return dict(grouped)
