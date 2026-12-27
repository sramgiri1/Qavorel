"""Runner integration for M11 lightweight backtests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .backtest_config import load_backtest_config
from .backtest_data_loader import load_backtest_candidates
from .backtest_report import append_backtest_summary_to_report, build_backtest_summary, build_filter_comparison, write_backtest_outputs
from .benchmark import BenchmarkProvider
from .bias_checks import run_bias_checks
from .strategy_runner import run_strategies


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_lightweight_backtest(config_path: str | Path | None = None, *, benchmark_provider: BenchmarkProvider | None = None) -> dict[str, Any]:
    config = load_backtest_config(config_path)
    generated_at = utc_now()
    candidates, loader_warnings = load_backtest_candidates(config)
    benchmark = benchmark_provider
    if benchmark is None and config.get("benchmark", {}).get("enabled", True):
        benchmark = BenchmarkProvider(config.get("benchmark", {}).get("symbol", "SPY"))
    strategy_results = run_strategies(candidates, config, benchmark)
    benchmark_available = bool(benchmark and not any(warning.startswith("benchmark_missing") for warning in getattr(benchmark, "warnings", [])))
    bias_warnings = run_bias_checks(candidates, strategy_results, config, benchmark_available)
    payload = {
        "generated_at": generated_at,
        "backtest_name": config.get("backtest_name", "alphahunter_m11_lightweight_backtest"),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "strategy_results": strategy_results,
        "filter_comparison": build_filter_comparison(strategy_results),
        "benchmark_available": benchmark_available,
        "bias_warnings": bias_warnings,
        "warnings": sorted(set(loader_warnings + bias_warnings + list(getattr(benchmark, "warnings", [])))),
        "errors": [],
        "summary": {},
        "output_paths": {},
    }
    payload["summary"] = build_backtest_summary(payload, config)
    output_paths = write_backtest_outputs(payload, config)
    payload["output_paths"] = output_paths
    payload["summary"]["output_paths"] = output_paths
    _rewrite_latest_report(config, payload["summary"], output_paths.get("latest_backtest_md", ""))
    update_run_log(config, "success", output_paths, None, payload["summary"])
    return payload


def write_backtest_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_backtest_config(config_path)
    output_dir = resolve_path(config["output"]["backtest_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "latest_lightweight_backtest.json"
    payload = {"generated_at": utc_now(), "status": "failed", "errors": [f"{type(error).__name__}: {error}"]}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    update_run_log(config, "failed", {"latest_backtest_json": str(path)}, str(error), {})
    return path


def update_run_log(config: dict[str, Any], status: str, paths: dict[str, str], error: str | None, summary: dict[str, Any]) -> None:
    run_log_path = config.get("input_files", {}).get("run_log_json") or "projects/alphahunter/output/nightly/run_log.json"
    path = resolve_path(run_log_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {}
    payload["lightweight_backtest"] = {
        "status": status,
        "output_paths": paths,
        "summary": summary,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _rewrite_latest_report(config: dict[str, Any], summary: dict[str, Any], report_path: str) -> None:
    if not config.get("integration", {}).get("include_backtest_summary_in_nightly_report", True):
        return
    report_json = config.get("input_files", {}).get("latest_report_json")
    if report_json:
        append_backtest_summary_to_report(report_json, summary, report_path)
