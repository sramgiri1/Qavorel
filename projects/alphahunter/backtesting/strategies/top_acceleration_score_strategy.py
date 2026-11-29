"""Top Acceleration Score strategy."""

from __future__ import annotations

from typing import Any

from strategies._helpers import component_score, eligible_scores, group_signals, selection, signal_value


class TopAccelerationScoreStrategy:
    strategy_name = "top_acceleration_score"

    def select(self, scores: list[dict[str, Any]], signals: list[dict[str, Any]], universe: list[dict[str, Any]], context: dict[str, Any]) -> dict[str, Any]:
        grouped = group_signals(signals)
        min_confidence = context.get("definition", {}).get("selection_rules", {}).get("min_confidence", 0.0)
        candidates = eligible_scores(scores, min_confidence)
        candidates.sort(
            key=lambda score: (
                component_score(score, "acceleration"),
                signal_value(grouped, score["ticker"], "revenue_growth_acceleration_3q"),
                score.get("total_score", 0),
                score.get("confidence", 0),
            ),
            reverse=True,
        )
        tickers = [score["ticker"] for score in candidates[: context["holding_count"]]]
        return selection(self.strategy_name, context["rebalance_date"], candidates, tickers, context["max_position_weight"])
