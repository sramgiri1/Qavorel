"""Deterministic explanations for Brain v2 candidates."""

from __future__ import annotations

from typing import Any

BANNED_TERMS = [
    "buy",
    "sell",
    "guaranteed",
    "will skyrocket",
    "sure thing",
    "financial advice",
    "next nvidia",
    "next sandisk",
    "will outperform",
]


def build_explanation(candidate: dict[str, Any]) -> dict[str, Any]:
    brain = candidate.get("brain_v2", {})
    positives = list(brain.get("positive_drivers", []))
    negatives = list(brain.get("negative_drivers", []))
    flags = brain.get("flags", {})
    why_parts = []
    if brain.get("components", {}).get("base_score_component", 0) >= 20:
        why_parts.append("base score was strong")
    if candidate.get("signals", {}).get("price_above_50dma") and candidate.get("signals", {}).get("price_above_200dma"):
        why_parts.append("price is above both major moving averages")
    if flags.get("volume", {}).get("relative_volume_high"):
        why_parts.append("relative volume is elevated")
    if candidate.get("tailwind", {}).get("category") != "none_or_unknown":
        why_parts.append(f"company data matches the {candidate['tailwind']['category']} tailwind category")
    if brain.get("new_entrant"):
        why_parts.append("it is a new entrant into the Top 25")
    why_now = "Ranked by Brain v2 because " + ", ".join(why_parts) + "." if why_parts else "Ranked by Brain v2 from available scanner inputs."
    explanation = {
        "why_now": _safe(why_now),
        "top_positive_drivers": positives[:5],
        "top_negative_drivers": negatives[:5],
        "risk_summary": ", ".join(candidate.get("risk_flags", [])) or "none_flagged",
        "missing_data_summary": ", ".join(candidate.get("missing_data", [])) or "none_flagged",
        "score_change_summary": _score_change_summary(brain),
        "catalyst_summary": _catalyst_summary(flags),
        "confidence_summary": f"Confidence is {candidate.get('confidence', 0):.2f}.",
    }
    assert_no_banned_language(" ".join(str(value) for value in explanation.values()))
    return explanation


def assert_no_banned_language(text: str) -> None:
    lowered = text.lower()
    hits = [term for term in BANNED_TERMS if term in lowered]
    if hits:
        raise ValueError(f"explanation contains banned language: {', '.join(hits)}")


def _score_change_summary(brain: dict[str, Any]) -> str:
    if brain.get("history_note") == "first_run_no_history":
        return "No previous run history was available."
    if brain.get("new_entrant"):
        return "New entrant into the Top 25 versus prior state."
    change = brain.get("score_change")
    if isinstance(change, (int, float)):
        return f"Base score changed by {change:+.2f} points versus prior state."
    return "No comparable prior score was available."


def _catalyst_summary(flags: dict[str, Any]) -> str:
    catalyst = flags.get("catalyst", {})
    earnings = flags.get("earnings", {})
    notes = []
    if earnings.get("upcoming_earnings_within_14d"):
        notes.append(f"upcoming earnings on {earnings.get('upcoming_earnings_date')}")
    if catalyst.get("recent_news_available"):
        notes.append(f"{catalyst.get('recent_news_count_7d', 0)} recent provider news items")
    if catalyst.get("catalyst_data_unavailable"):
        notes.append("catalyst data unavailable")
    return ", ".join(notes) if notes else "no catalyst flag"


def _safe(text: str) -> str:
    assert_no_banned_language(text)
    return text

