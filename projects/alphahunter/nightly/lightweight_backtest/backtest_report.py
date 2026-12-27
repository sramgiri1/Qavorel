"""Render and persist M11 lightweight backtest reports."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import resolve_path


BACKTEST_DISCLAIMER = (
    "This lightweight backtest is for research workflow validation only. "
    "It is not investment advice and does not recommend buying, selling, or holding any security. "
    "Historical results and tracked outcomes do not guarantee future performance."
)

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"trade\s+now",
    r"\bguaranteed\b",
    r"sure\s+thing",
    r"will\s+outperform",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def build_backtest_summary(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    strategy_results = payload.get("strategy_results", [])
    completed = sum(result.get("completed_candidate_count", 0) for result in strategy_results)
    pending = sum(sum(window.get("pending_candidate_count", 0) for window in result.get("windows", {}).values()) for result in strategy_results)
    summary = {
        "generated_at": payload.get("generated_at"),
        "backtest_name": config.get("backtest_name", "alphahunter_m11_lightweight_backtest"),
        "strategy_count": len(strategy_results),
        "completed_candidate_windows": completed,
        "pending_candidate_windows": pending,
        "benchmark_available": payload.get("benchmark_available", False),
        "best_strategy_5d": _best_strategy(strategy_results, "one_week"),
        "best_strategy_21d": _best_strategy(strategy_results, "one_month"),
        "best_strategy_63d": _best_strategy(strategy_results, "three_months"),
        "confidence_filter_summary": _filter_delta(strategy_results, "top_10_brain_v2", "top_10_confidence_filtered", "one_week"),
        "high_risk_filter_summary": _filter_delta(strategy_results, "top_10_brain_v2", "top_10_excluding_high_risk", "one_week"),
        "data_quality_filter_summary": _filter_delta(strategy_results, "top_10_brain_v2", "top_10_excluding_low_data_quality", "one_week"),
        "sample_size_warnings": sorted({window.get("sample_size_warning") for result in strategy_results for window in result.get("windows", {}).values() if window.get("sample_size_warning")}),
        "bias_warnings": payload.get("bias_warnings", []),
        "output_paths": {},
        "warnings": payload.get("warnings", []),
        "errors": payload.get("errors", []),
    }
    return summary


def build_filter_comparison(strategy_results: list[dict[str, Any]]) -> dict[str, Any]:
    names = [
        "top_10_brain_v2",
        "top_10_confidence_filtered",
        "top_10_excluding_high_risk",
        "top_10_excluding_low_data_quality",
        "price_above_200dma_filter",
        "top_10_breakout_candidates",
    ]
    by_name = {result["strategy_name"]: result for result in strategy_results}
    return {
        "strategies": {
            name: {
                window_name: {
                    "average_return": window.get("average_return"),
                    "median_return": window.get("median_return"),
                    "hit_rate": window.get("hit_rate"),
                    "average_excess_return": window.get("average_excess_return"),
                    "completed_sample_size": window.get("completed_candidate_count"),
                    "pending_sample_size": window.get("pending_candidate_count"),
                    "warnings": [window.get("sample_size_warning")] if window.get("sample_size_warning") else [],
                }
                for window_name, window in (by_name.get(name, {}).get("windows", {}) or {}).items()
            }
            for name in names
            if name in by_name
        }
    }


def write_backtest_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config["output"]
    paths = {
        "latest_backtest_json": resolve_path(output["latest_backtest_json"]),
        "latest_backtest_md": resolve_path(output["latest_backtest_md"]),
        "latest_backtest_summary_json": resolve_path(output["latest_backtest_summary_json"]),
        "strategy_results_json": resolve_path(output["strategy_results_json"]),
        "filter_comparison_json": resolve_path(output["filter_comparison_json"]),
    }
    history_dir = resolve_path(output["backtest_dir"]) / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    paths["history_snapshot"] = history_dir / f"{payload['generated_at'][:10]}_lightweight_backtest.json"
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    output_paths = {key: str(path) for key, path in paths.items()}
    payload["output_paths"] = output_paths
    payload.setdefault("summary", {})["output_paths"] = output_paths
    _write_json(paths["latest_backtest_json"], payload)
    _write_json(paths["latest_backtest_summary_json"], payload["summary"])
    _write_json(paths["strategy_results_json"], payload["strategy_results"])
    _write_json(paths["filter_comparison_json"], payload["filter_comparison"])
    _write_json(paths["history_snapshot"], payload)
    markdown = render_backtest_markdown(payload)
    if contains_banned_language(markdown):
        raise ValueError("backtest report contains blocked language outside the required disclaimer")
    paths["latest_backtest_md"].write_text(markdown, encoding="utf-8")
    return output_paths


def render_backtest_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    strategies = payload.get("strategy_results", [])
    lines = [
        "# AlphaHunter Lightweight Backtest",
        "",
        "## Lightweight Backtest Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Strategies evaluated: {summary.get('strategy_count', 0)}",
        f"- Completed candidate windows: {summary.get('completed_candidate_windows', 0)}",
        f"- Pending candidate windows: {summary.get('pending_candidate_windows', 0)}",
        f"- Benchmark available: {summary.get('benchmark_available')}",
        "",
        "## Data Coverage",
        "",
        f"- Candidate records loaded: {payload.get('candidate_count', 0)}",
        f"- Bias warnings: {', '.join(summary.get('bias_warnings', [])) or 'none'}",
        "",
        "## Important Limitations",
        "",
        "- Equal-weight candidate baskets only.",
        "- No execution, taxes, slippage, leverage, or portfolio accounting.",
        "- Results depend on available local outcome/history data.",
        "",
        "## Strategy Comparison",
        "",
        *_strategy_lines(strategies, "one_week"),
        "",
        "## 5-Day Results",
        "",
        *_strategy_lines(strategies, "one_week"),
        "",
        "## 21-Day Results",
        "",
        *_strategy_lines(strategies, "one_month"),
        "",
        "## 63-Day Results",
        "",
        *_strategy_lines(strategies, "three_months"),
        "",
        "## Benchmark Comparison",
        "",
        *_benchmark_lines(strategies),
        "",
        "## Best Performing Rules",
        "",
        *_best_lines(summary),
        "",
        "## Weakest Performing Rules",
        "",
        *_weakest_lines(strategies),
        "",
        "## Filter Comparison",
        "",
        *_json_lines(payload.get("filter_comparison", {}).get("strategies", {})),
        "",
        "## Risk Flag Outcome Comparison",
        "",
        *_risk_lines(strategies),
        "",
        "## Confidence Filter Results",
        "",
        f"- {json.dumps(summary.get('confidence_filter_summary', {}), sort_keys=True)}",
        "",
        "## Data Quality Filter Results",
        "",
        f"- {json.dumps(summary.get('data_quality_filter_summary', {}), sort_keys=True)}",
        "",
        "## Pending Windows",
        "",
        f"- Pending candidate windows: {summary.get('pending_candidate_windows', 0)}",
        "",
        "## Sample Size Warnings",
        "",
        f"- {', '.join(summary.get('sample_size_warnings', [])) or 'none'}",
        "",
        "## Recommended Scanner Calibration Notes",
        "",
        "- Review filters with low sample warnings before changing scanner weights.",
        "- Compare confidence and risk-filtered variants after more completed cohorts accumulate.",
        "",
        "## Disclaimer",
        "",
        BACKTEST_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def append_backtest_summary_to_report(report_json_path: str | Path, summary: dict[str, Any], report_path: str) -> None:
    json_path = resolve_path(report_json_path)
    if json_path.exists():
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        payload["lightweight_backtest_summary"] = summary
        payload["lightweight_backtest_report_path"] = report_path
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = json_path.with_suffix(".md")
    if not markdown_path.exists():
        return
    text = markdown_path.read_text(encoding="utf-8")
    if "## Lightweight Backtest Snapshot" in text:
        return
    section = "\n".join([
        "## Lightweight Backtest Snapshot",
        "",
        f"- Strategies evaluated: {summary.get('strategy_count', 0)}",
        f"- Completed candidate outcomes: {summary.get('completed_candidate_windows', 0)}",
        f"- Pending candidate outcomes: {summary.get('pending_candidate_windows', 0)}",
        f"- Best 5-day rule: {_strategy_summary(summary.get('best_strategy_5d'))}",
        f"- Best 21-day rule: {_strategy_summary(summary.get('best_strategy_21d'))}",
        f"- Confidence filter summary: {json.dumps(summary.get('confidence_filter_summary', {}), sort_keys=True)}",
        f"- High-risk exclusion summary: {json.dumps(summary.get('high_risk_filter_summary', {}), sort_keys=True)}",
        f"- Sample size warnings: {', '.join(summary.get('sample_size_warnings', [])) or 'none'}",
        f"- Full backtest report: {report_path}",
        "",
    ])
    marker = "## Disclaimer"
    text = text.replace(marker, section + marker) if marker in text else text + "\n\n" + section
    markdown_path.write_text(text, encoding="utf-8")


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(BACKTEST_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def _best_strategy(results: list[dict[str, Any]], window_name: str) -> dict[str, Any] | None:
    valid = [
        {"strategy_name": result["strategy_name"], "average_return": (result.get("windows", {}).get(window_name) or {}).get("average_return"), "completed_count": (result.get("windows", {}).get(window_name) or {}).get("completed_candidate_count", 0)}
        for result in results
        if isinstance((result.get("windows", {}).get(window_name) or {}).get("average_return"), (int, float))
    ]
    return max(valid, key=lambda item: item["average_return"]) if valid else None


def _filter_delta(results: list[dict[str, Any]], base_name: str, filtered_name: str, window_name: str) -> dict[str, Any]:
    by_name = {result["strategy_name"]: result for result in results}
    base = (by_name.get(base_name, {}).get("windows", {}).get(window_name) or {}).get("average_return")
    filtered = (by_name.get(filtered_name, {}).get("windows", {}).get(window_name) or {}).get("average_return")
    return {"base_strategy": base_name, "filtered_strategy": filtered_name, "base_average_return": base, "filtered_average_return": filtered, "delta": (filtered - base) if isinstance(base, (int, float)) and isinstance(filtered, (int, float)) else None}


def _strategy_lines(strategies: list[dict[str, Any]], window_name: str) -> list[str]:
    if not strategies:
        return ["- No strategy results available."]
    return [f"- {item['strategy_name']}: avg {_pct((item.get('windows', {}).get(window_name) or {}).get('average_return'))}, hit {_pct((item.get('windows', {}).get(window_name) or {}).get('hit_rate'))}, completed {(item.get('windows', {}).get(window_name) or {}).get('completed_candidate_count', 0)}" for item in strategies]


def _benchmark_lines(strategies: list[dict[str, Any]]) -> list[str]:
    lines = []
    for item in strategies:
        one_week = (item.get("windows", {}).get("one_week") or {})
        lines.append(f"- {item['strategy_name']}: average excess return {_pct(one_week.get('average_excess_return'))}, benchmark avg {_pct(one_week.get('benchmark_average_return'))}.")
    return lines or ["- Benchmark comparison unavailable."]


def _best_lines(summary: dict[str, Any]) -> list[str]:
    return [
        f"- 5-day: {_strategy_summary(summary.get('best_strategy_5d'))}",
        f"- 21-day: {_strategy_summary(summary.get('best_strategy_21d'))}",
        f"- 63-day: {_strategy_summary(summary.get('best_strategy_63d'))}",
    ]


def _weakest_lines(strategies: list[dict[str, Any]]) -> list[str]:
    rows = []
    for item in strategies:
        value = (item.get("windows", {}).get("one_week") or {}).get("average_return")
        if isinstance(value, (int, float)):
            rows.append((item["strategy_name"], value))
    return [f"- {name}: 5-day average {_pct(value)}" for name, value in sorted(rows, key=lambda row: row[1])[:5]] or ["- Not enough completed windows."]


def _risk_lines(strategies: list[dict[str, Any]]) -> list[str]:
    rows = [(item["strategy_name"], item.get("risk_flag_summary", {})) for item in strategies[:8]]
    return [f"- {name}: {json.dumps(summary, sort_keys=True)}" for name, summary in rows] or ["- No risk flag summary available."]


def _json_lines(rows: dict[str, Any]) -> list[str]:
    if not rows:
        return ["- No filter comparison available."]
    return [f"- {name}: {json.dumps(value, sort_keys=True)}" for name, value in rows.items()]


def _strategy_summary(item: dict[str, Any] | None) -> str:
    if not item:
        return "n/a"
    return f"{item.get('strategy_name')} ({_pct(item.get('average_return'))}, n={item.get('completed_count')})"


def _pct(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value * 100:.1f}%"


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
