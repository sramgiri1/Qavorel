"""Analyze performance by individual technical indicator flags."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .technical_metrics import calculate_cohort_metrics


def analyze_indicator_effectiveness(events: list[dict[str, Any]], windows: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    event_flags: dict[str, set[str]] = defaultdict(set)
    for event in events:
        event_id = str(event.get("event_id") or "")
        for flag in _list(event.get("indicator_flags")):
            event_flags[str(flag)].add(event_id)
        for key in ["technical_risks", "technical_conflicts"]:
            for flag in _list(event.get(key)):
                event_flags[str(flag)].add(event_id)
        for flag in _positive_flags(event):
            event_flags[flag].add(event_id)
    windows_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for window in windows:
        windows_by_event[str(window.get("event_id"))].append(window)
    minimum = int(config.get("metrics", {}).get("minimum_completed_windows_for_summary", 5))
    results: list[dict[str, Any]] = []
    for flag, event_ids in sorted(event_flags.items()):
        cohort_windows = [row for event_id in event_ids for row in windows_by_event.get(event_id, [])]
        for window_name in sorted({str(row.get("window_name")) for row in cohort_windows if row.get("window_name")}):
            rows = [row for row in cohort_windows if row.get("window_name") == window_name]
            metrics = calculate_cohort_metrics(flag, "technical_indicator_flag", window_name, rows, minimum_completed=minimum)
            results.append({"indicator_flag": flag, "window_name": window_name, "metrics": metrics})
    return results


def _positive_flags(event: dict[str, Any]) -> list[str]:
    # M19 primarily tracks mapped technical risks/conflicts from event snapshots. Positive
    # indicator flags are represented by label/subtype cohorts unless future snapshots add raw refs.
    flags = []
    label = str(event.get("technical_label") or "")
    subtype = str(event.get("technical_subtype") or "")
    if label:
        flags.append(label)
    if subtype:
        flags.append(f"{label} - {subtype}")
    return flags


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
