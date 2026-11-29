"""Build timeframe-specific views from global semantics inputs."""

from __future__ import annotations

from .decision_types import RewardRiskFramework, StopFramework, TimeframeView


def build_timeframe_views(*, trend_view: str, trade_action: str, stop_framework: StopFramework, reward_risk: RewardRiskFramework, primary_timeframe: str = "swing") -> list[TimeframeView]:
    tactical = stop_framework.tactical_stop
    swing = stop_framework.swing_invalidation
    structural = stop_framework.structural_invalidation
    thesis = stop_framework.thesis_invalidation
    return [
        TimeframeView("intraday", "Unavailable", "low", "Requires intraday data/VWAP.", "No intraday target context.", "unavailable", None, None, None, "Not evaluated for this report.", "Analysis Only"),
        TimeframeView("immediate", trend_view, "medium" if tactical.valid_for_execution else "low", trade_action, "Target 1 context only.", tactical.stop_type, tactical.level, tactical.level, reward_risk.rr_to_target_1_tactical, tactical.realism_label, trade_action),
        TimeframeView(primary_timeframe, trend_view, "medium" if stop_framework.primary_execution_stop_type != "unavailable" else "low", trade_action, "Target 1/2 swing context.", stop_framework.primary_execution_stop_type, tactical.level or swing.level, swing.level or tactical.level, reward_risk.displayed_rr, reward_risk.rr_action, trade_action),
        TimeframeView("position", trend_view, "low" if structural.level is None else "medium", "Position review only.", "Structural target context.", structural.stop_type, structural.level, structural.level, reward_risk.rr_to_target_2_structural, structural.realism_label, "Analysis Only"),
        TimeframeView("thesis", trend_view, "low", "Thesis review only.", "Analyst/business thesis context.", thesis.stop_type, thesis.level, thesis.level, None, thesis.realism_label, "Analysis Only"),
    ]
