"""Build technical performance cohorts."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from .technical_metrics import calculate_cohort_metrics


def build_cohort_memberships(events: list[dict[str, Any]]) -> dict[str, dict[str, set[str]]]:
    cohorts: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for event in events:
        event_id = str(event.get("event_id") or "")
        if not event_id:
            continue
        label = str(event.get("technical_label") or "Unknown")
        subtype = str(event.get("technical_subtype") or "")
        directional = str(event.get("directional_signal") or "UNKNOWN")
        alignment = str(event.get("alignment_category") or "insufficient_alignment_data")
        sector = str(event.get("sector_group") or "Other / Unknown")
        cohorts["technical_label"][label].add(event_id)
        if subtype:
            cohorts["technical_label"][f"{label} - {subtype}"].add(event_id)
        cohorts["directional_technical"][f"{directional} + {label}"].add(event_id)
        cohorts["alignment_category"][alignment].add(event_id)
        cohorts["sector_technical"][f"{sector} + {label}"].add(event_id)
        cleanliness = _cleanliness(label, subtype, event)
        cohorts["technical_cleanliness"][cleanliness].add(event_id)
        for risk in _list(event.get("technical_risks")):
            cohorts["technical_risk"][str(risk)].add(event_id)
        for conflict in _list(event.get("technical_conflicts")):
            cohorts["technical_risk"][str(conflict)].add(event_id)
    return {kind: dict(values) for kind, values in cohorts.items()}


def evaluate_cohorts(
    events: list[dict[str, Any]],
    windows: list[dict[str, Any]],
    config: dict[str, Any],
    *,
    include: Callable[[str], bool] | None = None,
) -> list[dict[str, Any]]:
    memberships = build_cohort_memberships(events)
    minimum = int(config.get("metrics", {}).get("minimum_completed_windows_for_summary", 5))
    windows_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in windows:
        windows_by_event[str(row.get("event_id"))].append(row)
    results: list[dict[str, Any]] = []
    for cohort_type, cohorts in memberships.items():
        if include and not include(cohort_type):
            continue
        for cohort_name, event_ids in cohorts.items():
            cohort_windows = [row for event_id in event_ids for row in windows_by_event.get(event_id, [])]
            for window_name in sorted({str(row.get("window_name")) for row in cohort_windows if row.get("window_name")}):
                rows = [row for row in cohort_windows if row.get("window_name") == window_name]
                results.append(
                    calculate_cohort_metrics(
                        cohort_name,
                        cohort_type,
                        window_name,
                        rows,
                        minimum_completed=minimum,
                    )
                )
    return results


def _cleanliness(label: str, subtype: str, event: dict[str, Any]) -> str:
    if subtype == "Clean":
        return "clean confirmation"
    if subtype == "With Risk":
        return "confirmation with risk"
    if "Overextended" in label:
        return "overextended"
    if event.get("technical_conflicts"):
        return "conflicting technicals"
    return "other technical state"


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
