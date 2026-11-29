"""JSON and Markdown report generation for AlphaHunter backtests."""

from __future__ import annotations

from typing import Any

DISCLAIMER = (
    "Backtest results are hypothetical, based on historical data and assumptions, "
    "and do not guarantee future performance. This report is for research purposes only "
    "and is not investment advice."
)


def build_summary(result: dict[str, Any]) -> dict[str, Any]:
    strategies = result.get("strategies", [])
    best_cagr = max(strategies, key=lambda item: item.get("cagr", float("-inf")))["strategy_name"] if strategies else None
    best_sharpe = max(strategies, key=lambda item: item.get("sharpe_ratio") or float("-inf"))["strategy_name"] if strategies else None
    lowest_drawdown = max(strategies, key=lambda item: item.get("max_drawdown", float("-inf")))["strategy_name"] if strategies else None
    return {
        "generated_at": result["generated_at"],
        "backtest_name": result["backtest_name"],
        "start_date": result["start_date"],
        "end_date": result["end_date"],
        "strategies_run": [strategy["strategy_name"] for strategy in strategies],
        "benchmark_symbol": result.get("benchmark", {}).get("benchmark_symbol"),
        "best_strategy_by_cagr": best_cagr,
        "best_strategy_by_sharpe": best_sharpe,
        "lowest_drawdown_strategy": lowest_drawdown,
        "performance_summary": {
            strategy["strategy_name"]: {
                "final_value": strategy["final_value"],
                "total_return": strategy["total_return"],
                "cagr": strategy["cagr"],
                "max_drawdown": strategy["max_drawdown"],
            }
            for strategy in strategies
        },
        "bias_warning_summary": result.get("bias_warnings", []),
        "validation_status": result["validation_status"],
        "warnings": result.get("warnings", []),
        "errors": result.get("errors", []),
    }


def render_markdown_report(result: dict[str, Any], summary: dict[str, Any]) -> str:
    performance_rows = [
        "| {strategy_name} | {final_value:.2f} | {total_return:.4f} | {cagr:.4f} | {max_drawdown:.4f} | {turnover:.4f} |".format(
            **strategy
        )
        for strategy in result.get("strategies", [])
    ]
    if not performance_rows:
        performance_rows.append("| None | 0.00 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |")
    bias_rows = [
        f"- {warning.get('check_name')}: {warning.get('status')} - {warning.get('message')}"
        for warning in result.get("bias_warnings", [])
    ] or ["- None recorded."]
    assumptions = result.get("assumptions", {})
    return "\n".join(
        [
            f"# {result['backtest_name']}",
            "",
            f"- Date range: {result['start_date']} to {result['end_date']}",
            f"- Initial capital: {result['initial_capital']}",
            f"- Benchmark: {summary.get('benchmark_symbol')}",
            "",
            "## Strategy Summary",
            f"- Strategies run: {', '.join(summary.get('strategies_run', []))}",
            f"- Best by CAGR: {summary.get('best_strategy_by_cagr')}",
            f"- Best by Sharpe: {summary.get('best_strategy_by_sharpe')}",
            f"- Lowest drawdown strategy: {summary.get('lowest_drawdown_strategy')}",
            "",
            "## Benchmark Summary",
            f"- Benchmark final value: {result.get('benchmark', {}).get('final_value')}",
            f"- Benchmark total return: {result.get('benchmark', {}).get('total_return')}",
            "",
            "## Performance Table",
            "| Strategy | Final Value | Total Return | CAGR | Max Drawdown | Turnover |",
            "| --- | --- | --- | --- | --- | --- |",
            *performance_rows,
            "",
            "## Drawdown Table",
            *[f"- {strategy['strategy_name']}: max drawdown {strategy['max_drawdown']:.4f}" for strategy in result.get("strategies", [])],
            "",
            "## Turnover Table",
            *[f"- {strategy['strategy_name']}: turnover {strategy['turnover']:.4f}; trades {strategy['trade_count']}" for strategy in result.get("strategies", [])],
            "",
            "## Bias Warnings",
            *bias_rows,
            "",
            "## Assumptions",
            f"- Transaction costs: {assumptions.get('transaction_costs')}",
            f"- Rebalance frequency: {assumptions.get('rebalance_frequency')}",
            f"- Position weighting: {assumptions.get('position_weighting')}",
            "",
            "## Limitations",
            "- Fixture mode uses synthetic historical data.",
            "- Results depend on configured assumptions and data completeness.",
            "- Provider-backed historical datasets are reserved for a later phase.",
            "",
            f"Disclaimer: {DISCLAIMER}",
            "",
        ]
    )
