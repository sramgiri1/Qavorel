"""Decision action label rules."""

from __future__ import annotations

from .decision_types import EventReactionAnalysis, RewardRiskFramework, StopFramework


def trade_action_from_inputs(*, readiness: str, stop_framework: StopFramework, reward_risk: RewardRiskFramework, event_reaction: EventReactionAnalysis) -> str:
    if event_reaction.post_event_risk_label in {"elevated", "severe"}:
        return "Post-Event Review Only" if event_reaction.post_event_risk_label == "elevated" else "Avoid New Entry"
    if reward_risk.displayed_rr_basis == "structural_invalidation":
        return "Weak R/R - tactical stop needed"
    if stop_framework.primary_execution_stop_type == "unavailable":
        return "Not Entry Ready - valid stop unavailable"
    if "entry-zone edge" in readiness.lower() or "near active entry zone" in readiness.lower():
        return "Entry-zone edge - R/R near threshold" if reward_risk.displayed_rr is not None and reward_risk.displayed_rr < 1.5 else "Entry Ready"
    if reward_risk.displayed_rr is not None and reward_risk.displayed_rr < 1.5:
        return "Weak R/R"
    if readiness in {"Entry Ready", "Entry Zone Active", "Breakout Active", "Support Entry Active", "Retest Entry Active"}:
        return "Entry Ready"
    if "pullback" in readiness.lower():
        return "Wait for Pullback"
    if "breakout" in readiness.lower():
        return "Wait for Breakout"
    if "retest" in readiness.lower():
        return "Wait for Retest"
    if readiness in {"Setup Not Available", "unavailable"}:
        return "Setup Not Available"
    return "Not Entry Ready"
