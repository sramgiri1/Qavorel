"""Component leader strategy."""

from __future__ import annotations

from typing import Any

from strategies._helpers import component_score, eligible_scores, median, risk_penalty, selection, top_quartile_threshold


class ComponentLeaderStrategy:
    strategy_name = "component_leader"

    def select(self, scores: list[dict[str, Any]], signals: list[dict[str, Any]], universe: list[dict[str, Any]], context: dict[str, Any]) -> dict[str, Any]:
        rules = context.get("definition", {}).get("selection_rules", {})
        candidates = eligible_scores(scores, rules.get("min_confidence", 0.0))
        growth_threshold = top_quartile_threshold([component_score(score, "growth") for score in candidates])
        acceleration_threshold = top_quartile_threshold([component_score(score, "acceleration") for score in candidates])
        momentum_median = median([component_score(score, "technical_momentum") for score in candidates])
        filtered = [
            score
            for score in candidates
            if component_score(score, "growth") >= growth_threshold
            and component_score(score, "acceleration") >= acceleration_threshold
            and component_score(score, "technical_momentum") >= momentum_median
            and risk_penalty(score) >= rules.get("min_risk_penalty", -15)
        ]
        filtered.sort(
            key=lambda score: (
                component_score(score, "growth"),
                component_score(score, "acceleration"),
                component_score(score, "technical_momentum"),
                risk_penalty(score),
            ),
            reverse=True,
        )
        tickers = [score["ticker"] for score in filtered[: context["holding_count"]]]
        return selection(self.strategy_name, context["rebalance_date"], filtered, tickers, context["max_position_weight"])
