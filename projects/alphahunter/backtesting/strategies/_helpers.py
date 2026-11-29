"""Shared strategy helpers."""

from __future__ import annotations

from typing import Any


def component_score(score: dict[str, Any], component_name: str) -> float:
    components = score.get("component_scores", [])
    if isinstance(components, dict):
        return float(components.get(component_name, 0.0))
    for component in components:
        if component.get("component_name") == component_name:
            return float(component.get("score", 0.0))
    return 0.0


def risk_penalty(score: dict[str, Any]) -> float:
    if "risk_penalty" in score:
        return float(score["risk_penalty"])
    return component_score(score, "risk_penalty")


def signal_value(signals_by_ticker: dict[str, dict[str, Any]], ticker: str, signal_name: str) -> float:
    signal = signals_by_ticker.get(ticker, {}).get(signal_name)
    if not signal:
        return 0.0
    value = signal.get("value")
    if isinstance(value, dict):
        return float(value.get("normalized_value") or value.get("reported_value") or 0.0)
    return float(value or 0.0)


def group_signals(signals: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for signal in signals:
        grouped.setdefault(signal["ticker"], {})[signal["signal_name"]] = signal
    return grouped


def eligible_scores(scores: list[dict[str, Any]], min_confidence: float = 0.0) -> list[dict[str, Any]]:
    return [
        score
        for score in scores
        if score.get("validation_status", "passed") != "failed"
        and float(score.get("confidence", 0.0)) >= min_confidence
    ]


def equal_weights(tickers: list[str], max_weight: float) -> dict[str, float]:
    if not tickers:
        return {}
    weight = min(1.0 / len(tickers), max_weight)
    return {ticker: weight for ticker in tickers}


def top_quartile_threshold(values: list[float]) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    index = max(0, int(len(sorted_values) * 0.75) - 1)
    return sorted_values[index]


def median(values: list[float]) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    midpoint = len(sorted_values) // 2
    if len(sorted_values) % 2:
        return sorted_values[midpoint]
    return (sorted_values[midpoint - 1] + sorted_values[midpoint]) / 2


def selection(strategy_name: str, rebalance_date: str, scores: list[dict[str, Any]], tickers: list[str], max_position_weight: float) -> dict[str, Any]:
    selected_records = [score for score in scores if score["ticker"] in tickers]
    return {
        "strategy_name": strategy_name,
        "rebalance_date": rebalance_date,
        "selected_tickers": tickers,
        "weights": equal_weights(tickers, max_position_weight),
        "selection_inputs": selected_records,
        "warnings": [],
    }
