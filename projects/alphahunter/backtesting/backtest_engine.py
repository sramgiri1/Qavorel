"""AlphaHunter Phase 10 backtesting engine."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from backtest_audit import file_hash, stable_hash, write_audit_file
from backtest_config import DEFAULT_BACKTEST_CONFIG_PATH, load_backtest_config, load_strategy_definitions, resolve_path
from backtest_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, read_json, write_json, write_text
from backtest_types import BacktestAuditRecord, BacktestResult, utc_now
from benchmark_comparison import benchmark_equity_curve
from bias_checks import (
    check_concentration_risk,
    check_incomplete_price_history,
    check_lookahead_bias,
    check_missing_benchmark_data,
    check_missing_delisted_symbols,
    check_stale_score_data,
    check_survivorship_bias,
    check_unrealistic_execution,
    summarize_bias_results,
)
from point_in_time import filter_available_scores, filter_available_signals
from portfolio_simulator import PortfolioSimulator
from rebalance_rules import generate_rebalance_dates
from report_generator import build_summary, render_markdown_report
from result_validator import validate_backtest_result
from strategy_registry import build_default_strategy_registry


class BacktestEngine:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_BACKTEST_CONFIG_PATH,
        *,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_backtest_config(self.config_path)
        self.output_dir = ensure_output_dir(output_dir)
        self.generated_at = generated_at or utc_now()
        self.strategy_definitions = load_strategy_definitions()
        self.registry = build_default_strategy_registry()

    def run(self) -> BacktestResult:
        universe_snapshots = read_json(resolve_path(self.config["universe_snapshots_file"]))
        signal_snapshots = read_json(resolve_path(self.config["signal_snapshots_file"]))
        score_snapshots = read_json(resolve_path(self.config["score_snapshots_file"]))
        price_history = read_json(resolve_path(self.config["price_history_file"]))
        benchmark_prices = read_json(resolve_path(self.config["benchmark_price_file"]))

        price_calendar = self._price_calendar(price_history)
        rebalance_dates = generate_rebalance_dates(
            self.config["start_date"],
            self.config["end_date"],
            self.config["rebalance_frequency"],
            price_calendar,
            self.config["rebalance_day"],
        )

        point_in_time_results = []
        bias_results = [
            check_survivorship_bias(universe_snapshots),
            check_missing_benchmark_data(benchmark_prices, rebalance_dates),
            check_unrealistic_execution(self.config["transaction_costs"]),
        ]
        selected_tickers: set[str] = set()
        strategy_results: list[dict[str, Any]] = []

        for strategy_name in self.config["strategies"]:
            simulator = PortfolioSimulator(
                strategy_name=strategy_name,
                registry=self.registry,
                config=self.config,
                universe_snapshots=universe_snapshots,
                signal_snapshots=signal_snapshots,
                score_snapshots=score_snapshots,
                price_history=price_history,
                benchmark_prices=benchmark_prices,
                rebalance_dates=rebalance_dates,
            )
            result = simulator.run()
            strategy_results.append(result)
            for holding in result.get("holdings_by_rebalance", []):
                selected_tickers.update(holding.get("selected_tickers", []))
            if result.get("holdings_by_rebalance"):
                bias_results.append(
                    check_concentration_risk(result["holdings_by_rebalance"], float(self.config["max_position_weight"]))
                )

        for rebalance_date in rebalance_dates:
            available_scores = filter_available_scores(score_snapshots, rebalance_date)
            available_signals = filter_available_signals(signal_snapshots, rebalance_date)
            pit_result = check_lookahead_bias(available_scores + available_signals, rebalance_date)
            stale_result = check_stale_score_data(available_scores, rebalance_date)
            point_in_time_results.append(pit_result.to_dict())
            bias_results.append(stale_result)

        bias_results.extend(
            [
                check_missing_delisted_symbols(selected_tickers, price_history, self.config["end_date"]),
                check_incomplete_price_history(selected_tickers, price_history, rebalance_dates),
            ]
        )

        benchmark_curve = benchmark_equity_curve(benchmark_prices, self.config["initial_capital"])
        benchmark = strategy_results[0] if strategy_results else {}
        benchmark_summary = {
            "benchmark_symbol": self.config["benchmark_symbol"],
            "final_value": benchmark_curve[-1]["value"] if benchmark_curve else 0.0,
            "equity_curve": benchmark_curve,
        }
        if strategy_results:
            benchmark_summary.update(
                {
                    "total_return": strategy_results[0].get("alpha_vs_benchmark", 0.0) * 0 + strategy_results[0].get("total_return", 0.0) - strategy_results[0].get("alpha_vs_benchmark", 0.0),
                    "max_drawdown": strategy_results[0].get("max_drawdown", 0.0) - strategy_results[0].get("alpha_vs_benchmark", 0.0),
                }
            )

        result_dict = {
            "backtest_name": self.config["backtest_name"],
            "backtest_version": self.config["backtest_version"],
            "generated_at": self.generated_at,
            "start_date": self.config["start_date"],
            "end_date": self.config["end_date"],
            "initial_capital": self.config["initial_capital"],
            "final_value": strategy_results[0]["final_value"] if strategy_results else self.config["initial_capital"],
            "benchmark_final_value": benchmark_curve[-1]["value"] if benchmark_curve else 0.0,
            "strategies": strategy_results,
            "benchmark": benchmark_summary,
            "assumptions": {
                "transaction_costs": self.config["transaction_costs"],
                "rebalance_frequency": self.config["rebalance_frequency"],
                "position_weighting": self.config["position_weighting"],
                "mode": self.config["mode"],
            },
            "bias_warnings": [result.to_dict() for result in bias_results if result.status in {"warning", "failed"}],
            "validation_status": "pending",
            "audit_path": None,
            "output_paths": {},
            "warnings": [result.message for result in bias_results if result.status == "warning"],
            "errors": [result.to_dict() for result in bias_results if result.status == "failed"],
        }
        validation = validate_backtest_result(result_dict)
        result_dict["validation_status"] = "passed" if validation.passed else "failed"
        result_dict["warnings"].extend(validation.warnings)
        result_dict["errors"].extend({"error_state": "validation_error", "message": error} for error in validation.errors)

        summary = build_summary(result_dict)
        output_paths = self._write_outputs(result_dict, summary)

        audit_record = BacktestAuditRecord(
            backtest_name=self.config["backtest_name"],
            backtest_version=self.config["backtest_version"],
            generated_at=self.generated_at,
            config_hash=stable_hash(self.config),
            universe_snapshots_hash=file_hash(resolve_path(self.config["universe_snapshots_file"])),
            signal_snapshots_hash=file_hash(resolve_path(self.config["signal_snapshots_file"])),
            score_snapshots_hash=file_hash(resolve_path(self.config["score_snapshots_file"])),
            price_history_hash=file_hash(resolve_path(self.config["price_history_file"])),
            benchmark_price_hash=file_hash(resolve_path(self.config["benchmark_price_file"])),
            strategy_definitions_hash=stable_hash(self.strategy_definitions),
            transaction_cost_assumptions=self.config["transaction_costs"],
            slippage_assumptions={"slippage_bps": self.config["transaction_costs"].get("slippage_bps")},
            rebalance_dates=rebalance_dates,
            strategies_run=self.config["strategies"],
            point_in_time_validation=point_in_time_results,
            bias_check_summary=summarize_bias_results(bias_results),
            metric_summary=summary.get("performance_summary", {}),
            warnings=result_dict["warnings"],
            errors=result_dict["errors"],
        )
        audit_path = write_audit_file(audit_record, self.output_dir)
        output_paths["audit"] = str(audit_path)
        result_dict["audit_path"] = str(audit_path)
        result_dict["output_paths"] = output_paths
        write_json(self.output_dir / "latest_backtest_result.json", result_dict)
        summary["validation_status"] = result_dict["validation_status"]
        write_json(self.output_dir / "latest_backtest_summary.json", summary)

        return BacktestResult(**result_dict)

    def _write_outputs(self, result: dict[str, Any], summary: dict[str, Any]) -> dict[str, str]:
        result_path = write_json(self.output_dir / "latest_backtest_result.json", result)
        summary_path = write_json(self.output_dir / "latest_backtest_summary.json", summary)
        errors_path = write_json(self.output_dir / "latest_backtest_errors.json", result.get("errors", []))
        equity_curves_path = write_json(
            self.output_dir / "latest_equity_curves.json",
            {
                strategy["strategy_name"]: strategy["equity_curve"] for strategy in result.get("strategies", [])
            }
            | {"benchmark": result.get("benchmark", {}).get("equity_curve", [])},
        )
        trades_path = write_json(
            self.output_dir / "latest_trades.json",
            {strategy["strategy_name"]: strategy["trades"] for strategy in result.get("strategies", [])},
        )
        holdings_path = write_json(
            self.output_dir / "latest_holdings_by_rebalance.json",
            {strategy["strategy_name"]: strategy["holdings_by_rebalance"] for strategy in result.get("strategies", [])},
        )
        report_path = write_text(self.output_dir / "latest_backtest_report.md", render_markdown_report(result, summary))
        return {
            "result": str(result_path),
            "summary": str(summary_path),
            "errors": str(errors_path),
            "equity_curves": str(equity_curves_path),
            "trades": str(trades_path),
            "holdings_by_rebalance": str(holdings_path),
            "report": str(report_path),
        }

    def _price_calendar(self, price_history: dict[str, list[dict[str, Any]]]) -> list[str]:
        dates = set()
        for records in price_history.values():
            dates.update(record["date"] for record in records)
        return sorted(dates)


def run_backtest(
    config_path: str | Path = DEFAULT_BACKTEST_CONFIG_PATH,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    generated_at: str | None = None,
) -> BacktestResult:
    return BacktestEngine(config_path=config_path, output_dir=output_dir, generated_at=generated_at).run()
