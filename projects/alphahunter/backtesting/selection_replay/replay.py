"""Point-in-time replay of the nightly selection pipeline."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .cache import load_cached_history, universe_tickers
from .constituents import constituents_as_of
from .metrics import sleeve_metrics, turnover_rate
from .pipeline import load_live_fundamentals, pin_as_of, plans_from_pipeline, run_nightly_pipeline_as_of, write_pit_inputs
from .portfolio import buy_and_hold_curve, equal_weight_curve, run_sleeve
from .prices import load_actions, pit_history


def sample_session_dates(spy_history: list[dict[str, Any]], *, warmup_days: int = 756, step: int = 21) -> list[str]:
    dates = [str(row.get("date") or "")[:10] for row in spy_history if row.get("date")]
    if len(dates) <= warmup_days + 5:
        return []
    usable = dates[warmup_days:-2]
    return usable[:: max(1, int(step))]


def run_selection_replay(
    *,
    cache_dir: Path,
    work_dir: Path,
    sample_step: int = 21,
    warmup_days: int = 756,
    start_value: float = 100_000.0,
    consecutive_turnover_sessions: int = 10,
) -> dict[str, Any]:
    cache_dir = Path(cache_dir)
    work_dir = Path(work_dir)
    checkpoint_path = work_dir / "checkpoint.json"
    resume = checkpoint_path.exists()
    if work_dir.exists() and not resume:
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    universe = universe_tickers()
    spy_payload = load_cached_history(cache_dir, "SPY")
    spy_actions = load_actions(cache_dir, "SPY")
    spy_history_full = pit_history(
        spy_payload.get("price_history") or [],
        as_of=str((spy_payload.get("price_history") or [{}])[-1].get("date") or "9999-12-31"),
        splits=spy_actions.get("splits") or [],
        dividends=spy_actions.get("dividends") or [],
        already_unadjusted=bool(spy_payload.get("split_unadjusted")),
    )
    sample_dates = sample_session_dates(spy_history_full, warmup_days=warmup_days, step=sample_step)
    histories = _load_all_histories(cache_dir, universe["all"])
    fundamentals = load_live_fundamentals()
    end_date = str(spy_history_full[-1]["date"])[:10]
    sessions = [str(row.get("date"))[:10] for row in spy_history_full if sample_dates and str(row.get("date"))[:10] >= sample_dates[0] and str(row.get("date"))[:10] <= end_date]

    core_samples = []
    emerging_samples = []
    core_picks_log = []
    emerging_picks_log = []
    pit_histories_latest: dict[str, list[dict[str, Any]]] = {}
    done_dates: set[str] = set()
    if resume:
        saved = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        core_samples = list(saved.get("core_samples") or [])
        emerging_samples = list(saved.get("emerging_samples") or [])
        core_picks_log = list(saved.get("core_picks") or [])
        emerging_picks_log = list(saved.get("emerging_picks") or [])
        done_dates = {str(row.get("date")) for row in core_picks_log}

    for as_of in sample_dates:
        if as_of in done_dates:
            continue
        pin_as_of(as_of)
        write_pit_inputs(output_root=work_dir, cache_dir=cache_dir, histories=histories, as_of=as_of, fundamentals=fundamentals)
        result = run_nightly_pipeline_as_of(work_dir)
        core_plans, emerging_plans = plans_from_pipeline(result, as_of)
        core_samples.append({"date": as_of, "plans": core_plans})
        emerging_samples.append({"date": as_of, "plans": emerging_plans})
        core_picks_log.append({"date": as_of, "tickers": [item["ticker"] for item in core_plans]})
        emerging_picks_log.append({"date": as_of, "tickers": [item["ticker"] for item in emerging_plans]})
        (work_dir / "checkpoint.json").write_text(
            json.dumps({"core_samples": core_samples, "emerging_samples": emerging_samples, "core_picks": core_picks_log, "emerging_picks": emerging_picks_log}),
            encoding="utf-8",
        )

    # Daily marks use the end-of-window continuous series so trade prices stay consistent.
    trade_histories = _pit_histories(cache_dir, histories, as_of=end_date)
    core = run_sleeve(sample_picks=core_samples, histories=trade_histories, sessions=sessions, start_value=start_value, end_date=end_date)
    emerging = run_sleeve(sample_picks=emerging_samples, histories=trade_histories, sessions=sessions, start_value=start_value, end_date=end_date)
    spy_curve = buy_and_hold_curve(trade_histories.get("SPY") or spy_history_full, sessions, start_value)
    members_by_date = {session: constituents_as_of(session) + [ticker for ticker in universe["emerging_seeds"] if ticker not in set(constituents_as_of(session))] for session in sessions[:: max(1, len(sessions) // 50 or 1)]}
    # Fill member map for every session from the nearest prior sample of membership.
    filled_members = {}
    last_members = constituents_as_of(sessions[0]) if sessions else []
    for session in sessions:
        if session in members_by_date:
            last_members = members_by_date[session]
        filled_members[session] = last_members
    ew_curve = equal_weight_curve(trade_histories, filled_members, sessions, start_value)

    consecutive = _consecutive_turnover(
        cache_dir=cache_dir,
        work_dir=work_dir / "consecutive",
        histories=histories,
        spy_history=spy_history_full,
        count=consecutive_turnover_sessions,
        fundamentals=fundamentals,
    )

    core_turnovers = [turnover_rate(prev["tickers"], curr["tickers"]) for prev, curr in zip(core_picks_log, core_picks_log[1:])]
    emerging_turnovers = [turnover_rate(prev["tickers"], curr["tickers"]) for prev, curr in zip(emerging_picks_log, emerging_picks_log[1:])]
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "mode": "nightly_pipeline_point_in_time_replay",
        "sample_step_sessions": sample_step,
        "warmup_days": warmup_days,
        "sample_dates": sample_dates,
        "sample_count": len(sample_dates),
        "end_date": end_date,
        "rank_band": 0.50,
        "market_cap_policy": "dropped",
        "biases": [
            "Survivorship remains for emerging seeds: today's seed list is used on historical dates.",
            "S&P membership is reconstructed from chinobing/historical_sp500_constituents change history.",
            "Missing historical news, earnings calendars, and point-in-time fundamentals.",
            "Market cap is a point-in-time approximation: today's market cap scaled by the as-of traded price over today's price.",
            "Fundamentals used for quality scores are today's provider snapshot, not historical filings.",
            "Selection is replayed on a sampled schedule; daily marks use the resulting holdings.",
            "Prices are continuous as of each date, with the latest price equal to the traded price.",
        ],
        "core_top5": sleeve_metrics(equity_curve=core["equity_curve"], trades=core["trades"], exposures=core["exposures"], turnovers=core_turnovers),
        "emerging_leaders": sleeve_metrics(equity_curve=emerging["equity_curve"], trades=emerging["trades"], exposures=emerging["exposures"], turnovers=emerging_turnovers),
        "spy": sleeve_metrics(equity_curve=spy_curve, trades=[], exposures=[1.0] * max(0, len(spy_curve)), turnovers=[]),
        "equal_weight_universe": sleeve_metrics(equity_curve=ew_curve, trades=[], exposures=[1.0] * max(0, len(ew_curve)), turnovers=[]),
        "consecutive_turnover": consecutive,
        "core_picks": core_picks_log,
        "emerging_picks": emerging_picks_log,
        "core_trades": core["trades"],
        "emerging_trades": emerging["trades"],
        "equity_curves": {
            "core_top5": core["equity_curve"],
            "emerging_leaders": emerging["equity_curve"],
            "spy": spy_curve,
            "equal_weight_universe": ew_curve,
        },
    }


def _load_all_histories(cache_dir: Path, tickers: list[str]) -> dict[str, dict[str, Any]]:
    loaded = {}
    for ticker in tickers:
        payload = load_cached_history(cache_dir, ticker)
        if payload.get("price_history"):
            loaded[ticker] = payload
    return loaded


def _pit_histories(cache_dir: Path, histories: dict[str, dict[str, Any]], *, as_of: str) -> dict[str, list[dict[str, Any]]]:
    out = {}
    for ticker, payload in histories.items():
        actions = load_actions(cache_dir, ticker)
        out[ticker] = pit_history(
            payload.get("price_history") or [],
            as_of=as_of,
            splits=actions.get("splits") or [],
            dividends=actions.get("dividends") or [],
            already_unadjusted=bool(payload.get("split_unadjusted")),
        )
    return out


def _consecutive_turnover(
    *,
    cache_dir: Path,
    work_dir: Path,
    histories: dict[str, dict[str, Any]],
    spy_history: list[dict[str, Any]],
    count: int,
    fundamentals: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dates = [str(row.get("date"))[:10] for row in spy_history if row.get("date")]
    window = dates[-(count + 1) : -1] if len(dates) > count + 1 else dates[:-1]
    core_logs = []
    emerging_logs = []
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    for as_of in window:
        pin_as_of(as_of)
        write_pit_inputs(output_root=work_dir, cache_dir=cache_dir, histories=histories, as_of=as_of, fundamentals=fundamentals or {})
        result = run_nightly_pipeline_as_of(work_dir)
        core_plans, emerging_plans = plans_from_pipeline(result, as_of)
        core_logs.append({"date": as_of, "tickers": [item["ticker"] for item in core_plans]})
        emerging_logs.append({"date": as_of, "tickers": [item["ticker"] for item in emerging_plans]})
    return {
        "sessions": window,
        "core_average_turnover": _avg_turnover(core_logs),
        "emerging_average_turnover": _avg_turnover(emerging_logs),
        "core_picks": core_logs,
        "emerging_picks": emerging_logs,
    }


def _avg_turnover(logs: list[dict[str, Any]]) -> float | None:
    values = [turnover_rate(prev["tickers"], curr["tickers"]) for prev, curr in zip(logs, logs[1:])]
    return None if not values else round(sum(values) / len(values), 4)
