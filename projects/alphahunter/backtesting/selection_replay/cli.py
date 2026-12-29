"""CLI for the live selection-path point-in-time replay."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .cache import DEFAULT_CACHE_DIR, fetch_and_cache_history, universe_tickers
from .prices import fetch_and_cache_actions
from .replay import run_selection_replay


DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/backtests/selection_replay")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay Qavorel Core Top 5 and Emerging Leaders selection point-in-time.")
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--period", default="10y")
    parser.add_argument("--sample-step", type=int, default=21, help="Replay selection every N trading sessions after warmup.")
    parser.add_argument("--warmup-days", type=int, default=756)
    parser.add_argument("--skip-fetch", action="store_true")
    parser.add_argument("--max-tickers", type=int, default=0, help="Optional cap for smoke runs.")
    args = parser.parse_args(argv)

    cache_dir = Path(args.cache_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    fetch_meta = {"skipped": True}
    if not args.skip_fetch:
        tickers = None
        if args.max_tickers:
            from .cache import universe_tickers

            tickers = universe_tickers()["all"][: args.max_tickers]
        fetch_meta = fetch_and_cache_history(cache_dir=cache_dir, period=args.period, tickers=tickers)
    actions_meta = fetch_and_cache_actions(cache_dir, universe_tickers()["all"])
    result = run_selection_replay(
        cache_dir=cache_dir,
        work_dir=output_dir / "work",
        sample_step=args.sample_step,
        warmup_days=args.warmup_days,
    )
    result["fetch"] = fetch_meta
    result["corporate_actions"] = actions_meta
    json_path = output_dir / "latest_selection_replay.json"
    md_path = output_dir / "latest_selection_replay.md"
    json_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown(result), encoding="utf-8")
    print(f"Selection replay written to {json_path}")
    print(f"Core Top 5 total return: {result.get('core_top5', {}).get('total_return')}")
    print(f"Emerging Leaders total return: {result.get('emerging_leaders', {}).get('total_return')}")
    print(f"SPY total return: {result.get('spy', {}).get('total_return')}")
    return 0


def _render_markdown(result: dict) -> str:
    lines = [
        "# Qavorel selection-path replay",
        "",
        f"- Generated at: {result.get('generated_at')}",
        f"- Sample dates: {result.get('sample_count')}",
        f"- Sample step: every {result.get('sample_step_sessions')} sessions",
        f"- Warmup: {result.get('warmup_days')} sessions",
        "",
        "## Core Top 5",
        _metrics_block(result.get("core_top5") or {}),
        "",
        "## Emerging Leaders",
        _metrics_block(result.get("emerging_leaders") or {}),
        "",
        "## SPY",
        _metrics_block(result.get("spy") or {}),
        "",
        "## Equal-weight universe",
        _metrics_block(result.get("equal_weight_universe") or {}),
        "",
        "## Consecutive-session turnover",
        f"- sessions: {', '.join((result.get('consecutive_turnover') or {}).get('sessions') or [])}",
        f"- core: {(result.get('consecutive_turnover') or {}).get('core_average_turnover')}",
        f"- emerging: {(result.get('consecutive_turnover') or {}).get('emerging_average_turnover')}",
        "",
        "## Remaining biases",
    ]
    lines.extend(f"- {item}" for item in result.get("biases") or [])
    return "\n".join(lines) + "\n"


def _metrics_block(metrics: dict) -> str:
    keys = [
        "total_return",
        "cagr",
        "max_drawdown",
        "sharpe",
        "win_rate",
        "average_win",
        "average_loss",
        "trade_count",
        "exposure",
        "average_turnover",
    ]
    return "\n".join(f"- {key}: {metrics.get(key)}" for key in keys)
