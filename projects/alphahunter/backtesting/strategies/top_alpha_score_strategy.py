"""Top Alpha Score strategy."""

from __future__ import annotations

from typing import Any

from strategies._helpers import eligible_scores, risk_penalty, selection


class TopAlphaScoreStrategy:
    strategy_name = "top_alpha_score"

    def select(self, scores: list[dict[str, Any]], signals: list[dict[str, Any]], universe: list[dict[str, Any]], context: dict[str, Any]) -> dict[str, Any]:
        min_confidence = context.get("definition", {}).get("selection_rules", {}).get("min_confidence", 0.0)
        candidates = eligible_scores(scores, min_confidence)
        candidates.sort(key=lambda score: (score.get("total_score", 0), score.get("confidence", 0), risk_penalty(score)), reverse=True)
        tickers = [score["ticker"] for score in candidates[: context["holding_count"]]]
        return selection(self.strategy_name, context["rebalance_date"], candidates, tickers, context["max_position_weight"])
