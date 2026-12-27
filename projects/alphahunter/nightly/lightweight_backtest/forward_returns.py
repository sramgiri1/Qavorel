"""Forward return calculations for selected backtest candidates."""

from __future__ import annotations

from typing import Any

from .backtest_types import CandidateForwardReturn


def calculate_forward_returns(
    selection: dict[str, Any],
    windows: dict[str, int],
    benchmark_provider: Any | None = None,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    candidate = selection.get("candidate") or selection
    outcome = candidate.get("outcome_context") or {}
    outcome_windows = outcome.get("outcome_windows") or {}
    results = []
    for window_name, trading_days in windows.items():
        window = outcome_windows.get(window_name) or {}
        status = window.get("status") or "pending"
        forward_return = _number(window.get("return_value"))
        target_price = _number(window.get("target_price"))
        target_price_date = window.get("target_price_date") or window.get("target_date")
        warnings = []
        errors = []
        if not window:
            status = "pending"
            warnings.append("outcome_window_missing")
        if candidate.get("selection_price") is None:
            status = "unavailable"
            errors.append("selection_price_missing")
        benchmark_return = None
        if benchmark_provider is not None:
            benchmark = benchmark_provider.window_return(candidate.get("selection_date"), window_name, int(trading_days))
            benchmark_return = benchmark.benchmark_return
            if benchmark.status != "complete":
                warnings.extend(benchmark.warnings)
        cost_drag = _cost_drag(selection, candidate, config)
        if isinstance(forward_return, (int, float)):
            forward_return = float(forward_return) - cost_drag
        excess_return = (forward_return - benchmark_return) if isinstance(forward_return, (int, float)) and isinstance(benchmark_return, (int, float)) else None
        results.append(CandidateForwardReturn(
            ticker=candidate.get("ticker"),
            selection_date=candidate.get("selection_date"),
            window_name=window_name,
            trading_days=int(trading_days),
            selection_price=_number(candidate.get("selection_price")),
            target_price=target_price,
            target_price_date=target_price_date,
            forward_return=forward_return,
            transaction_cost=cost_drag,
            benchmark_return=benchmark_return,
            excess_return=excess_return,
            status=status,
            warnings=warnings,
            errors=errors,
        ).to_dict())
    return results


def _cost_drag(selection: dict[str, Any], candidate: dict[str, Any], config: dict[str, Any] | None) -> float:
    costs = (config or {}).get("transaction_costs") if isinstance((config or {}).get("transaction_costs"), dict) else {}
    commission_bps = float(costs.get("commission_bps", 1.0) or 0.0)
    slippage_bps = float(costs.get("slippage_bps", 5.0) or 0.0)
    commission_per_trade = float(costs.get("commission_per_trade", 0.0) or 0.0)
    notional = float(candidate.get("selection_price") or 0.0) or 1.0
    round_trip_bps = 2.0 * (commission_bps + slippage_bps)
    commission_drag = (2.0 * commission_per_trade) / notional if notional else 0.0
    return (round_trip_bps / 10000.0) + commission_drag


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None
