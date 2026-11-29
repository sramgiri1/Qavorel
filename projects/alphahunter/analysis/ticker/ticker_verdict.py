"""Qavorel grades and verdict generation."""

from __future__ import annotations

from typing import Any


def build_grades(
    *,
    technical: dict[str, Any],
    momentum: dict[str, Any],
    volume: dict[str, Any],
    relative_strength: dict[str, Any],
    sentiment: dict[str, Any],
    news: dict[str, Any],
    setup_plan: dict[str, Any],
    fundamental_grade: dict[str, Any],
) -> dict[str, Any]:
    grades = {
        "Technical Grade": _grade(_technical_score(technical)),
        "Momentum Grade": _grade(_momentum_score(momentum)),
        "Volume Grade": _grade(_volume_score(volume)),
        "Relative Strength Grade": _grade(_relative_score(relative_strength)),
        "Market/Sector Alignment Grade": _grade(_sentiment_score(sentiment)),
        "Catalyst Grade": _grade(_catalyst_score(news)),
        "Risk/Reward Grade": _grade(_rr_score(setup_plan)),
        "Growth Grade": fundamental_grade.get("growth_grade", "N/A"),
        "Profitability Grade": fundamental_grade.get("profitability_grade", "N/A"),
        "Valuation Grade": fundamental_grade.get("valuation_grade", "N/A"),
        "Balance Sheet Grade": fundamental_grade.get("balance_sheet_grade", "N/A"),
        "Cash Flow Grade": fundamental_grade.get("cash_flow_grade", "N/A"),
        "Fundamental Snapshot Grade": fundamental_grade.get("composite_fundamental_grade") or fundamental_grade.get("grade", "N/A"),
        "Setup Quality Grade": _grade(_setup_score(setup_plan)),
    }
    numeric = [_grade_value(value) for value in grades.values() if value != "N/A"]
    average = sum(numeric) / len(numeric) if numeric else 2
    overall = "Bullish" if average >= 4.2 else "Neutral Bullish" if average >= 3.4 else "Neutral" if average >= 2.5 else "Cautious" if average >= 1.6 else "Bearish"
    grades["Overall Qavorel View"] = overall
    return grades


def build_verdict(payload: dict[str, Any]) -> dict[str, Any]:
    grades = payload.get("qavorel_grades", {})
    setup = payload.get("setup_plan", {})
    technical = payload.get("technical_indicators", {})
    news = payload.get("news_catalyst", {})
    sentiment = payload.get("sentiment_evidence", {})
    bullish = []
    bearish = []
    if technical.get("price_above_sma50"):
        bullish.append("Price is above the 50-day moving average.")
    else:
        bearish.append("Price is below or has not confirmed the 50-day moving average.")
    if technical.get("price_above_sma200"):
        bullish.append("Price is above the 200-day moving average.")
    else:
        bearish.append("Price is below or lacks 200-day confirmation.")
    if sentiment.get("sentiment_gate_status") in {"passed", "warning"}:
        bullish.append(f"Market/sector sentiment status is {sentiment.get('sentiment_gate_status')}.")
    if news.get("severe_negative_count"):
        bearish.append("Severe negative catalyst evidence requires manual review.")
    if setup.get("reward_risk_from_current") and setup.get("reward_risk_from_current") >= 1.8:
        bullish.append("Current reward/risk is acceptable by Qavorel thresholds.")
    elif setup.get("plan_status") == "complete":
        bearish.append("Current reward/risk is not compelling yet.")
    if not bullish:
        bullish.append("Bullish case requires confirmation from price, volume, and catalyst follow-through.")
    if not bearish:
        bearish.append("Primary risk is a failed setup, sector reversal, or negative catalyst shift.")
    trend_view = grades.get("Overall Qavorel View", "Neutral")
    setup_action = _setup_action(setup, news)
    execution_readiness = _execution_readiness(setup, setup_action)
    reason_summary = _reason_summary(setup, setup_action, trend_view)
    return {
        "overall_label": trend_view,
        "trend_view": trend_view,
        "setup_action": setup_action,
        "execution_readiness": execution_readiness,
        "reason_summary": reason_summary,
        "time_horizons": {
            "intraday_immediate": _horizon(setup, "1-3 days"),
            "swing": _horizon(setup, "2-6 weeks"),
            "position": _horizon(setup, "3-6 months"),
        },
        "bullish_case": bullish,
        "bearish_case": bearish,
        "what_would_change_view": [
            "Break above resistance or breakout trigger with volume confirmation.",
            "Lose invalidation level or fail the 50-day moving average.",
            "News/catalyst tone shifts materially.",
            "Sector or market regime flips risk-off.",
        ],
    }


def _setup_action(setup: dict[str, Any], news: dict[str, Any]) -> str:
    if news.get("severe_negative_count"):
        return "Blocked - severe negative catalyst requires manual review"
    if setup.get("plan_status") != "complete":
        return "Analysis only - setup plan unavailable"
    if setup.get("readiness_status") == "Weak R/R":
        return "Analysis only - weak current reward/risk"
    if setup.get("invalidation_type") == "structural":
        return "Analysis only - structural stop is too wide"
    if setup.get("readiness_status") in {"Entry Ready", "Entry Zone Active"}:
        return "Setup review - entry conditions active"
    return f"Wait - {setup.get('readiness_status') or 'entry conditions not active'}"


def _execution_readiness(setup: dict[str, Any], setup_action: str) -> str:
    if setup.get("plan_status") != "complete":
        return "not execution ready"
    if setup_action.startswith("Setup review"):
        return "research-ready; execution still requires separate final gates"
    if "weak current reward/risk" in setup_action:
        return "not execution ready - weak R/R"
    if "structural stop" in setup_action:
        return "not execution ready - tactical stop unavailable"
    return "not execution ready"


def _reason_summary(setup: dict[str, Any], setup_action: str, trend_view: str) -> str:
    rr = setup.get("reward_risk_from_current")
    stop = setup.get("stop_realism_label")
    readiness = setup.get("readiness_status")
    if "weak current reward/risk" in setup_action:
        return f"{trend_view} trend context, but current reward/risk is {rr}; wait for a better entry or tighter risk."
    if "structural stop" in setup_action:
        return f"{trend_view} trend context, but invalidation is structural only ({stop}); do not treat it as a tactical entry."
    return f"{trend_view} trend context with setup status {readiness}."


def _horizon(setup: dict[str, Any], horizon: str) -> dict[str, Any]:
    readiness = str(setup.get("readiness_status") or "Setup Not Available")
    label = "bullish" if readiness in {"Entry Ready", "Entry Zone Active"} else "cautious" if readiness in {"Wait for Pullback", "Trigger Pending"} else "neutral"
    return {"label": label, "confidence": "medium" if setup.get("plan_status") == "complete" else "low", "horizon": horizon, "invalidation_condition": setup.get("invalidation_level")}


def _technical_score(t: dict[str, Any]) -> int:
    return sum(1 for key in ["price_above_sma20", "price_above_sma50", "price_above_sma200", "sma50_above_sma200"] if t.get(key))


def _momentum_score(m: dict[str, Any]) -> int:
    return (1 if (m.get("rsi_14") or 0) > 50 else 0) + (1 if (m.get("macd_histogram") or 0) > 0 else 0) + (1 if (m.get("roc_20d") or 0) > 0 else 0)


def _volume_score(v: dict[str, Any]) -> int:
    rel = v.get("relative_volume") or 0
    return 4 if rel >= 1.4 else 3 if rel >= 0.8 else 2


def _relative_score(rs: dict[str, Any]) -> int:
    label = rs.get("relative_strength_label")
    return 4 if label == "strong" else 2 if label == "weak" else 3


def _sentiment_score(sentiment: dict[str, Any]) -> int:
    status = sentiment.get("sentiment_gate_status")
    return 4 if status == "passed" else 3 if status == "warning" else 2 if status == "penalized" else 1 if status == "blocked" else 2


def _catalyst_score(news: dict[str, Any]) -> int:
    if news.get("severe_negative_count"):
        return 1
    if news.get("negative_count"):
        return 2
    if news.get("positive_count"):
        return 4
    return 3 if news.get("status") not in {"unavailable", "disabled"} else 2


def _rr_score(setup: dict[str, Any]) -> int:
    rr = setup.get("reward_risk_from_current") or 0
    return 5 if rr >= 3 else 4 if rr >= 2 else 3 if rr >= 1.5 else 2


def _setup_score(setup: dict[str, Any]) -> int:
    if setup.get("plan_status") != "complete":
        return 1
    return 5 if setup.get("readiness_status") in {"Entry Ready", "Entry Zone Active"} else 3


def _grade(score: int | float) -> str:
    if score >= 5:
        return "A"
    if score >= 4:
        return "B"
    if score >= 3:
        return "C"
    if score >= 2:
        return "D"
    return "F"


def _grade_value(grade: str) -> int:
    return {"A": 5, "B": 4, "C": 3, "D": 2, "F": 1}.get(str(grade), 3)
