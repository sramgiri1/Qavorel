"""Deterministic strategy definitions for lightweight backtests."""

from __future__ import annotations

from typing import Any, Callable

from .backtest_types import StrategyDefinition


def strategy_definitions(config: dict[str, Any]) -> list[StrategyDefinition]:
    score_threshold = config.get("strategy_settings", {}).get("score_threshold", 75)
    return [
        StrategyDefinition("top_10_brain_v2", "Top 10 by Brain v2 score.", ["rank by brain_v2_score"], [], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_25_brain_v2", "Top 25 by Brain v2 score.", ["rank by brain_v2_score"], [], ["descending brain_v2_score"], 25),
        StrategyDefinition("top_10_confidence_filtered", "Top 10 with confidence threshold.", ["rank by brain_v2_score"], ["confidence >= min_confidence"], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_25_confidence_filtered", "Top 25 with confidence threshold.", ["rank by brain_v2_score"], ["confidence >= min_confidence"], ["descending brain_v2_score"], 25),
        StrategyDefinition("top_10_excluding_high_risk", "Top 10 excluding high-risk candidates.", ["rank by brain_v2_score"], ["exclude high risk"], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_10_excluding_low_data_quality", "Top 10 excluding low data-quality candidates.", ["rank by brain_v2_score"], ["data_quality >= min_data_quality"], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_10_breakout_candidates", "Top 10 breakout candidates.", ["breakout_flag true"], ["breakout_flag"], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_10_new_entrants", "Top 10 new entrants.", ["new_entrant_flag true"], ["new_entrant_flag"], ["descending brain_v2_score"], 10),
        StrategyDefinition("top_review_queue", "Top review queue candidates.", ["review queue priority"], ["review_queue_priority available"], ["descending review_queue_priority"], 10),
        StrategyDefinition("score_threshold_75", f"Candidates with Brain v2 score >= {score_threshold}.", ["brain_v2_score threshold"], [f"brain_v2_score >= {score_threshold}"], ["descending brain_v2_score"], None),
        StrategyDefinition("price_above_200dma_filter", "Top 10 with price above 200DMA.", ["rank by brain_v2_score"], ["price_above_200dma true"], ["descending brain_v2_score"], 10),
    ]


def apply_strategy(candidates: list[dict[str, Any]], strategy: StrategyDefinition, config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    filtered = list(candidates)
    settings = config.get("strategy_settings", {})
    if strategy.strategy_name in {"top_10_confidence_filtered", "top_25_confidence_filtered"}:
        threshold = float(settings.get("min_confidence", 0.70))
        filtered = [item for item in filtered if _number(item.get("confidence")) is not None and _number(item.get("confidence")) >= threshold]
    elif strategy.strategy_name == "top_10_excluding_high_risk":
        filtered = [item for item in filtered if not _is_high_risk(item)]
    elif strategy.strategy_name == "top_10_excluding_low_data_quality":
        threshold = float(settings.get("min_data_quality", 0.65))
        filtered = [item for item in filtered if _number(item.get("data_quality")) is not None and _number(item.get("data_quality")) >= threshold]
    elif strategy.strategy_name == "top_10_breakout_candidates":
        filtered = [item for item in filtered if item.get("breakout_flag")]
    elif strategy.strategy_name == "top_10_new_entrants":
        filtered = [item for item in filtered if item.get("new_entrant_flag")]
    elif strategy.strategy_name == "top_review_queue":
        filtered = [item for item in filtered if _number(item.get("review_queue_priority")) is not None]
    elif strategy.strategy_name == "score_threshold_75":
        threshold = float(settings.get("score_threshold", 75))
        filtered = [item for item in filtered if (_number(item.get("brain_v2_score")) or 0) >= threshold]
    elif strategy.strategy_name == "price_above_200dma_filter":
        filtered = [item for item in filtered if item.get("price_above_200dma") is True]
    if strategy.strategy_name == "top_review_queue":
        key: Callable[[dict[str, Any]], tuple[float, float]] = lambda item: (_number(item.get("review_queue_priority")) or 0, _number(item.get("brain_v2_score")) or 0)
    else:
        key = lambda item: (_number(item.get("brain_v2_score")) or -1, _number(item.get("confidence")) or 0)
    ranked = sorted(filtered, key=key, reverse=True)
    if not ranked:
        warnings.append(f"{strategy.strategy_name}:no_candidates_selected")
    top_n = strategy.top_n
    if top_n is not None:
        ranked = ranked[:top_n]
    return ranked, warnings


def _is_high_risk(candidate: dict[str, Any]) -> bool:
    if candidate.get("quality_status") == "high_risk":
        return True
    flags = {str(flag).lower() for flag in candidate.get("risk_flags", [])}
    severe = {"high_debt", "low_liquidity", "low_confidence", "low_data_quality", "provider_conflict", "data_fetch_error"}
    return bool(flags & severe) or len(flags) >= 3


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None
