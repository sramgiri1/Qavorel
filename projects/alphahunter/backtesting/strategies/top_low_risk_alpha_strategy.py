"""Low-risk Alpha Score strategy."""

from __future__ import annotations

from typing import Any

from strategies._helpers import eligible_scores, risk_penalty, selection


class TopLowRiskAlphaStrategy:
    strategy_name = "low_risk_alpha"

    def select(self, scores: list[dict[str, Any]], signals: list[dict[str, Any]], universe: list[dict[str, Any]], context: dict[str, Any]) -> dict[str, Any]:
        rules = context.get("definition", {}).get("selection_rules", {})
        candidates = [
            score
            for score in eligible_scores(scores, rules.get("min_confidence", 0.0))
            if score.get("total_score", 0) >= rules.get("min_score", 70)
            and risk_penalty(score) >= rules.get("min_risk_penalty", -10)
        ]
        candidates.sort(key=lambda score: (score.get("total_score", 0), risk_penalty(score), score.get("confidence", 0)), reverse=True)
        tickers = [score["ticker"] for score in candidates[: context["holding_count"]]]
        return selection(self.strategy_name, context["rebalance_date"], candidates, tickers, context["max_position_weight"])
