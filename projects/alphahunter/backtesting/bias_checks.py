"""Bias checks for AlphaHunter backtests."""

from __future__ import annotations

from collections import Counter
from typing import Any

from backtest_types import BiasCheckResult
from point_in_time import assert_no_future_selection_data


def check_lookahead_bias(selection_inputs: list[dict[str, Any]], rebalance_date: str) -> BiasCheckResult:
    errors = assert_no_future_selection_data(selection_inputs, rebalance_date)
    return BiasCheckResult(
        check_name="lookahead_bias",
        status="failed" if errors else "passed",
        severity="critical" if errors else "info",
        message="Future-dated selection inputs detected." if errors else "No future-dated selection inputs detected.",
        affected_tickers=[error.split()[0] for error in errors],
        affected_dates=[rebalance_date] if errors else [],
        recommended_action="Exclude future-dated inputs before strategy selection." if errors else "No action required.",
    )


def check_survivorship_bias(universe_snapshots: list[dict[str, Any]]) -> BiasCheckResult:
    ticker_sets = [set(record["ticker"] for record in snapshot.get("records", [])) for snapshot in universe_snapshots]
    if len(ticker_sets) > 1 and all(tickers == ticker_sets[0] for tickers in ticker_sets):
        return BiasCheckResult(
            "survivorship_bias",
            "warning",
            "medium",
            "Universe snapshots contain identical tickers across all periods.",
            sorted(ticker_sets[0]),
            [snapshot.get("snapshot_date", "") for snapshot in universe_snapshots],
            "Verify that historical membership includes removed or inactive securities.",
        )
    return BiasCheckResult("survivorship_bias", "passed", "info", "Universe membership changes or is explicitly time-stamped.")


def check_missing_delisted_symbols(selected_tickers: set[str], price_history: dict[str, list[dict[str, Any]]], end_date: str) -> BiasCheckResult:
    missing = []
    for ticker in selected_tickers:
        records = price_history.get(ticker, [])
        if records and records[-1]["date"] < end_date:
            missing.append(ticker)
    return BiasCheckResult(
        "missing_delisted_symbols",
        "warning" if missing else "passed",
        "medium" if missing else "info",
        "Selected tickers have price histories ending before the test end date." if missing else "No selected ticker disappears before the test end date.",
        sorted(missing),
        [end_date] if missing else [],
        "Add terminal prices or explicit delisting handling." if missing else "No action required.",
    )


def check_stale_score_data(score_records: list[dict[str, Any]], rebalance_date: str, max_age_days: int = 21) -> BiasCheckResult:
    stale = []
    rebalance_month = rebalance_date[:7]
    for record in score_records:
        available = record.get("available_at", "")
        if available and available[:7] != rebalance_month:
            stale.append(record.get("ticker", "UNKNOWN"))
    return BiasCheckResult(
        "stale_score_data",
        "warning" if stale else "passed",
        "low" if stale else "info",
        "Some score inputs are older than the current rebalance month." if stale else "Score inputs match the current rebalance month.",
        sorted(set(stale)),
        [rebalance_date] if stale else [],
        f"Refresh score snapshots or document stale-data tolerance up to {max_age_days} days." if stale else "No action required.",
    )


def check_missing_benchmark_data(benchmark_prices: list[dict[str, Any]], rebalance_dates: list[str]) -> BiasCheckResult:
    price_dates = {record["date"] for record in benchmark_prices}
    missing_dates = [date for date in rebalance_dates if date not in price_dates]
    return BiasCheckResult(
        "missing_benchmark_data",
        "warning" if missing_dates else "passed",
        "medium" if missing_dates else "info",
        "Benchmark prices are missing for some rebalance dates." if missing_dates else "Benchmark prices cover rebalance dates.",
        [],
        missing_dates,
        "Add benchmark prices or remove uncovered dates." if missing_dates else "No action required.",
    )


def check_incomplete_price_history(selected_tickers: set[str], price_history: dict[str, list[dict[str, Any]]], rebalance_dates: list[str]) -> BiasCheckResult:
    missing = []
    price_dates_by_ticker = {ticker: {record["date"] for record in records} for ticker, records in price_history.items()}
    for ticker in selected_tickers:
        dates = price_dates_by_ticker.get(ticker, set())
        if any(date not in dates for date in rebalance_dates):
            missing.append(ticker)
    return BiasCheckResult(
        "incomplete_price_history",
        "warning" if missing else "passed",
        "medium" if missing else "info",
        "Selected tickers lack price data for one or more rebalance dates." if missing else "Selected tickers have price data for rebalance dates.",
        sorted(set(missing)),
        rebalance_dates if missing else [],
        "Use explicit missing-price handling." if missing else "No action required.",
    )


def check_unrealistic_execution(transaction_costs: dict[str, float]) -> BiasCheckResult:
    total = sum(float(transaction_costs.get(key, 0)) for key in ["commission_per_trade", "commission_bps", "slippage_bps", "market_impact_bps"])
    return BiasCheckResult(
        "unrealistic_execution",
        "warning" if total == 0 else "passed",
        "medium" if total == 0 else "info",
        "Transaction costs and slippage are all zero." if total == 0 else "Execution friction assumptions are non-zero.",
        [],
        [],
        "Add non-zero execution friction assumptions." if total == 0 else "No action required.",
    )


def check_concentration_risk(holdings_by_rebalance: list[dict[str, Any]], max_position_weight: float) -> BiasCheckResult:
    offenders = []
    dates = []
    for snapshot in holdings_by_rebalance:
        for ticker, holding in snapshot.get("positions", {}).items():
            if holding.get("weight", 0) > max_position_weight + 1e-9:
                offenders.append(ticker)
                dates.append(snapshot.get("date", ""))
    return BiasCheckResult(
        "concentration_risk",
        "warning" if offenders else "passed",
        "medium" if offenders else "info",
        "Some holdings exceed configured max position weight." if offenders else "Holdings stay within configured concentration limit.",
        sorted(set(offenders)),
        sorted(set(dates)),
        "Reduce position weight caps or increase holding count." if offenders else "No action required.",
    )


def summarize_bias_results(results: list[BiasCheckResult]) -> dict[str, int]:
    return dict(Counter(result.status for result in results))
