"""AlphaHunter Brain v2 ranking layer."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .breakout_flags import detect_breakout_flags
from .catalysts import catalyst_score, detect_catalyst_flags
from .earnings_flags import detect_earnings_flags
from .explanations import build_explanation
from .ranking import assign_brain_ranks, clamp, ranking_bucket
from .score_history import annotate_history
from .sector_relative import add_sector_relative_fields
from .volume_flags import detect_volume_flags


def apply_brain_v2(
    candidates: list[dict[str, Any]],
    brain_config: dict[str, Any],
    nightly_config: dict[str, Any],
    previous_state: dict[str, Any] | None,
    generated_at: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    previous_state = previous_state or {}
    top_n = int(brain_config.get("top_n") or nightly_config.get("top_n", 25))
    gainer_threshold = float(brain_config.get("history", {}).get("score_gainer_threshold", 8))
    working = [dict(candidate) for candidate in candidates]
    add_sector_relative_fields(working, brain_config)
    _preannotate_history(working, previous_state)
    for candidate in working:
        _score_candidate(candidate, brain_config, nightly_config, previous_state_available=bool(previous_state), generated_at=generated_at)
    assign_brain_ranks(working)
    annotate_history(working, previous_state, top_n, gainer_threshold)
    for candidate in working:
        _score_candidate(candidate, brain_config, nightly_config, previous_state_available=bool(previous_state), generated_at=generated_at)
    ranked = assign_brain_ranks(working)
    annotate_history(ranked, previous_state, top_n, gainer_threshold)
    for candidate in ranked:
        candidate["brain_v2"]["explanation"] = build_explanation(candidate)
    summary = build_brain_summary(ranked, generated_at, brain_config, top_n)
    return ranked, summary


def write_brain_outputs(candidates: list[dict[str, Any]], summary: dict[str, Any], output_dir: Path, top_n: int) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "brain_v2_top_25": output_dir / "brain_v2_top_25.json",
        "brain_v2_summary": output_dir / "brain_v2_summary.json",
    }
    paths["brain_v2_top_25"].write_text(json.dumps(candidates[:top_n], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["brain_v2_summary"].write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return paths


def build_brain_summary(candidates: list[dict[str, Any]], generated_at: str, brain_config: dict[str, Any], top_n: int) -> dict[str, Any]:
    top = candidates[:top_n]
    sector_counts: dict[str, int] = defaultdict(int)
    tailwinds: Counter[str] = Counter()
    for candidate in top:
        sector_counts[candidate.get("signals", {}).get("sector") or "unknown"] += 1
        tailwinds[candidate.get("tailwind", {}).get("category", "none_or_unknown")] += 1
    return {
        "generated_at": generated_at,
        "brain_name": brain_config.get("brain_name", "alphahunter_brain_v2"),
        "candidates_scored": len(candidates),
        "top_25_count": len(top),
        "new_entrant_count": sum(1 for item in top if item.get("brain_v2", {}).get("new_entrant")),
        "score_gainer_count": sum(1 for item in top if item.get("brain_v2", {}).get("score_gainer")),
        "breakout_candidate_count": sum(1 for item in top if item.get("brain_v2", {}).get("flags", {}).get("breakout", {}).get("fresh_breakout_candidate")),
        "volume_surge_count": sum(1 for item in top if item.get("brain_v2", {}).get("flags", {}).get("volume", {}).get("relative_volume_high")),
        "upcoming_earnings_count": sum(1 for item in top if item.get("brain_v2", {}).get("flags", {}).get("earnings", {}).get("upcoming_earnings_within_14d")),
        "high_risk_count": sum(1 for item in top if item.get("brain_v2", {}).get("risk_penalty_component", 0) <= -10),
        "low_confidence_count": sum(1 for item in top if item.get("confidence", 1) < 0.65),
        "sector_summary": dict(sector_counts),
        "tailwind_summary": dict(tailwinds),
        "warnings": [],
        "errors": [],
    }


def _score_candidate(candidate: dict[str, Any], brain_config: dict[str, Any], nightly_config: dict[str, Any], *, previous_state_available: bool, generated_at: str) -> None:
    brain = candidate.setdefault("brain_v2", {})
    signals = candidate.get("signals", {})
    weights = brain_config.get("weights", {})
    breakout = detect_breakout_flags(candidate, brain_config)
    volume = detect_volume_flags(candidate, float(nightly_config.get("min_avg_dollar_volume_30d", 0)))
    earnings = detect_earnings_flags(candidate, brain_config, generated_at)
    catalyst = detect_catalyst_flags(candidate, brain_config)
    catalyst_points, catalyst_notes = catalyst_score(catalyst, earnings)
    components = {
        "base_score_component": clamp(float(candidate.get("score", 0)) / 100 * float(weights.get("base_score", 35)), 0, float(weights.get("base_score", 35))),
        "sector_relative_component": clamp(float(brain.get("sector_relative_score", 5)), 0, float(weights.get("sector_relative_score", 15))),
        "momentum_confirmation_component": _momentum_points(signals, weights),
        "volume_confirmation_component": _volume_points(signals, weights),
        "tailwind_component": clamp(float(candidate.get("tailwind", {}).get("score", 0)), 0, float(weights.get("tailwind_score", 10))),
        "catalyst_component": clamp(catalyst_points, 0, float(weights.get("catalyst_score", 10))),
        "score_change_component": _score_change_points(brain, previous_state_available),
    }
    risk_penalty = _risk_penalty(candidate, breakout, volume, brain_config)
    raw = sum(components.values()) + risk_penalty
    score = round(clamp(raw, 0, 100), 2)
    positive, negative = _drivers(candidate, components, risk_penalty, breakout, volume, earnings, catalyst_notes)
    brain.update({
        "brain_v2_score": score,
        "ranking_bucket": ranking_bucket(score),
        "components": {key: round(value, 2) for key, value in components.items()},
        "risk_penalty_component": round(risk_penalty, 2),
        "flags": {"breakout": breakout, "volume": volume, "earnings": earnings, "catalyst": catalyst},
        "positive_drivers": positive,
        "negative_drivers": negative,
        "confidence": candidate.get("confidence", 0),
        "why_now": "",
    })


def _preannotate_history(candidates: list[dict[str, Any]], previous: dict[str, Any]) -> None:
    for candidate in candidates:
        prior = previous.get(candidate["ticker"])
        brain = candidate.setdefault("brain_v2", {})
        if prior:
            brain["score_change"] = _delta(candidate.get("score"), prior.get("previous_score"))
            brain["previous_rank"] = prior.get("previous_brain_v2_rank") or prior.get("previous_rank")
        else:
            brain["score_change"] = None
            brain["previous_rank"] = None
            brain["history_note"] = "first_run_no_history" if not previous else "new_ticker"


def _momentum_points(signals: dict[str, Any], weights: dict[str, Any]) -> float:
    score = 0.0
    if signals.get("price_above_50dma") is True:
        score += 3
    if signals.get("price_above_200dma") is True:
        score += 4
    if isinstance(signals.get("distance_from_52_week_high"), (int, float)) and signals["distance_from_52_week_high"] >= -0.05:
        score += 4
    if isinstance(signals.get("price_return_3m"), (int, float)) and signals["price_return_3m"] > 0:
        score += 2
    if isinstance(signals.get("price_return_6m"), (int, float)) and signals["price_return_6m"] > 0:
        score += 2
    return clamp(score, 0, float(weights.get("momentum_confirmation", 15)))


def _volume_points(signals: dict[str, Any], weights: dict[str, Any]) -> float:
    score = 0.0
    rel = signals.get("relative_volume_30d")
    if isinstance(rel, (int, float)):
        if rel >= 2.0:
            score += 7
        elif rel >= 1.5:
            score += 5
        elif rel >= 1.2:
            score += 3
    if isinstance(signals.get("dollar_volume_change_30d_vs_90d"), (int, float)) and signals["dollar_volume_change_30d_vs_90d"] > 0:
        score += 3
    return clamp(score, 0, float(weights.get("volume_confirmation", 10)))


def _score_change_points(brain: dict[str, Any], previous_state_available: bool) -> float:
    if brain.get("new_entrant"):
        return 3.0
    change = brain.get("score_change")
    if not previous_state_available:
        return 2.0
    if isinstance(change, (int, float)):
        if change >= 8:
            return 5.0
        if change >= 4:
            return 3.0
        if change >= 0:
            return 1.0
        return 0.0
    return 3.0


def _risk_penalty(candidate: dict[str, Any], breakout: dict[str, bool], volume: dict[str, bool], brain_config: dict[str, Any]) -> float:
    risk = brain_config.get("risk", {})
    penalty = 0.0
    signals = candidate.get("signals", {})
    flags = set(candidate.get("risk_flags", []))
    if risk.get("penalize_low_confidence", True) and candidate.get("confidence", 1) < 0.65:
        penalty -= 5
    if signals.get("provider_quality_band") in {"low", "very_low"}:
        penalty -= 5
    if "price_below_200dma" in flags or signals.get("price_above_200dma") is False:
        penalty -= 5
    if risk.get("penalize_far_below_52w_high", True) and isinstance(signals.get("distance_from_52_week_high"), (int, float)) and signals["distance_from_52_week_high"] < -0.30:
        penalty -= 5
    if risk.get("penalize_extreme_recent_runup", True) and breakout.get("extended_risk_flag"):
        penalty -= 4
    if volume.get("liquidity_warning") or "low_liquidity" in flags:
        penalty -= 6
    if risk.get("penalize_missing_fundamentals", True) and "missing_fundamentals" in flags:
        penalty -= 3
    if "high_debt_to_equity" in flags:
        penalty -= 4
    if "negative_free_cash_flow" in flags:
        penalty -= 3
    if signals.get("provider_conflicts"):
        penalty -= 3
    return clamp(penalty, -float(risk.get("max_total_penalty", 25)), 0)


def _drivers(candidate: dict[str, Any], components: dict[str, float], risk_penalty: float, breakout: dict[str, bool], volume: dict[str, bool], earnings: dict[str, Any], catalyst_notes: list[str]) -> tuple[list[str], list[str]]:
    positive = []
    negative = []
    if components["base_score_component"] >= 20:
        positive.append("strong_base_score")
    if components["sector_relative_component"] >= 11:
        positive.append("sector_relative_leader")
    if components["momentum_confirmation_component"] >= 10:
        positive.append("momentum_confirmation")
    if volume.get("relative_volume_high"):
        positive.append("volume_surge")
    if breakout.get("fresh_breakout_candidate"):
        positive.append("breakout_candidate")
    if candidate.get("tailwind", {}).get("category") != "none_or_unknown":
        positive.append(f"tailwind_{candidate['tailwind']['category']}")
    if earnings.get("upcoming_earnings_within_14d"):
        positive.append("upcoming_earnings_window")
    positive.extend(catalyst_notes)
    if risk_penalty < 0:
        negative.append(f"brain_risk_penalty_{abs(risk_penalty):.0f}")
    if candidate.get("missing_data"):
        negative.append("missing_data")
    if candidate.get("confidence", 1) < 0.65:
        negative.append("low_confidence")
    return positive, negative


def _delta(current: Any, prior: Any) -> float | None:
    if isinstance(current, (int, float)) and isinstance(prior, (int, float)):
        return round(float(current) - float(prior), 2)
    return None

