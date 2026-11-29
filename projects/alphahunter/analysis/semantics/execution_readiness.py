"""Execution-readiness labels for Qavorel semantics."""

from __future__ import annotations

from .decision_types import EventReactionAnalysis, StopFramework


def execution_readiness_label(*, source_workflow: str, trade_action: str, stop_framework: StopFramework, event_reaction: EventReactionAnalysis, broker_requested: bool = False) -> str:
    if source_workflow in {"live-canary-dry-run", "live-canary-1", "live-5"}:
        return "Live Locked"
    if not broker_requested:
        return "Research Only"
    if event_reaction.post_event_risk_label in {"elevated", "severe"}:
        return "Sandbox Blocked" if "sandbox" in source_workflow else "Production Preview Blocked"
    if stop_framework.primary_execution_stop_type == "unavailable":
        return "Sandbox Blocked" if "sandbox" in source_workflow else "Production Preview Blocked"
    if trade_action == "Entry Ready":
        if "prod" in source_workflow:
            return "Production Preview Possible"
        if "sandbox" in source_workflow:
            return "Sandbox Review Possible"
    return "Execution Not Requested" if not broker_requested else "Sandbox Blocked"
