"""Point-in-time replay that calls the live selection path."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.core_watchlist.analysis_universe import write_analysis_universe
from projects.alphahunter.nightly.core_watchlist.core_watchlist_builder import build_core_watchlist
from projects.alphahunter.nightly.core_watchlist.core_watchlist_config import load_core_watchlist_config
from projects.alphahunter.nightly.core_watchlist.provider_cache_loader import clear_provider_cache_memo
from projects.alphahunter.nightly.core_watchlist.top5_selector import select_sp500_top5
from projects.alphahunter.nightly.emerging_leaders.emerging_selector import select_emerging_leaders
from projects.alphahunter.nightly.emerging_leaders.emerging_universe import load_emerging_context

from .cache import load_cached_history, universe_tickers
from .metrics import sleeve_metrics, turnover_rate
from .simulate import simulate_trade


def slice_history(history: list[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    return [row for row in history if str(row.get("date") or "")[:10] <= as_of]


def sample_session_dates(spy_history: list[dict[str, Any]], *, warmup_days: int = 756, step: int = 5) -> list[str]:
    dates = [str(row.get("date") or "")[:10] for row in spy_history if row.get("date")]
    if len(dates) <= warmup_days + 5:
        return []
    usable = dates[warmup_days:-2]
    return usable[:: max(1, int(step))]


def run_selection_replay(
    *,
    cache_dir: Path,
    work_dir: Path,
    sample_step: int = 5,
    warmup_days: int = 756,
    start_value: float = 100_000.0,
) -> dict[str, Any]:
    cache_dir = Path(cache_dir)
    work_dir = Path(work_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    universe = universe_tickers()
    spy = load_cached_history(cache_dir, "SPY")
    spy_history = spy.get("price_history") or []
    sample_dates = sample_session_dates(spy_history, warmup_days=warmup_days, step=sample_step)
    histories = _load_all_histories(cache_dir, universe["all"])
    core_curve = [{"date": sample_dates[0], "value": start_value}] if sample_dates else []
    emerging_curve = [{"date": sample_dates[0], "value": start_value}] if sample_dates else []
    spy_curve = [{"date": sample_dates[0], "value": start_value}] if sample_dates else []
    core_trades: list[dict[str, Any]] = []
    emerging_trades: list[dict[str, Any]] = []
    core_picks_log: list[dict[str, Any]] = []
    emerging_picks_log: list[dict[str, Any]] = []
    core_exposures: list[float] = []
    emerging_exposures: list[float] = []
    core_turnovers: list[float] = []
    emerging_turnovers: list[float] = []
    previous_core: list[str] = []
    previous_emerging: list[str] = []
    core_value = start_value
    emerging_value = start_value
    spy_value = start_value
    spy_by_date = {str(row.get("date"))[:10]: row for row in spy_history}

    for index, as_of in enumerate(sample_dates):
        next_sample = sample_dates[index + 1] if index + 1 < len(sample_dates) else None
        pit_dir = work_dir / as_of
        _write_pit_caches(pit_dir, histories, as_of, universe)
        core_picks, emerging_picks = _select_as_of(pit_dir, as_of)
        core_tickers = [item["ticker"] for item in core_picks]
        emerging_tickers = [item["ticker"] for item in emerging_picks]
        core_picks_log.append({"date": as_of, "tickers": core_tickers})
        emerging_picks_log.append({"date": as_of, "tickers": emerging_tickers})
        if previous_core:
            core_turnovers.append(turnover_rate(previous_core, core_tickers))
        if previous_emerging:
            emerging_turnovers.append(turnover_rate(previous_emerging, emerging_tickers))
        previous_core = core_tickers
        previous_emerging = emerging_tickers
        core_value, core_trade_batch, core_exposure = _apply_sleeve(core_value, core_picks, histories, as_of, until_date=next_sample)
        emerging_value, emerging_trade_batch, emerging_exposure = _apply_sleeve(emerging_value, emerging_picks, histories, as_of, until_date=next_sample)
        core_trades.extend(core_trade_batch)
        emerging_trades.extend(emerging_trade_batch)
        core_exposures.append(core_exposure)
        emerging_exposures.append(emerging_exposure)
        mark_date = next_sample or _next_session_date(spy_history, as_of) or as_of
        spy_value = _spy_mark(spy_value, spy_by_date, as_of, mark_date)
        core_curve.append({"date": mark_date, "value": round(core_value, 4)})
        emerging_curve.append({"date": mark_date, "value": round(emerging_value, 4)})
        spy_curve.append({"date": mark_date, "value": round(spy_value, 4)})

    spy_metrics = sleeve_metrics(equity_curve=spy_curve, trades=[], exposures=[1.0] * max(0, len(spy_curve) - 1), turnovers=[])
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "mode": "selection_path_point_in_time_replay",
        "sample_step_sessions": sample_step,
        "warmup_days": warmup_days,
        "sample_dates": sample_dates,
        "sample_count": len(sample_dates),
        "biases": [
            "Survivorship: the replay uses today's S&P 500 constituents and today's emerging seed lists.",
            "Missing historical news, earnings calendars, and point-in-time fundamentals.",
            "Today's market cap and sector labels are reused on historical dates.",
            "Directional-signal and technical-indicator files are omitted; Top 5 uses the live OHLCV plan-repair path.",
            "Dates are sampled every N sessions for runtime; intervening sessions are not independently reselected.",
            "Yahoo Close is split-adjusted; the cache reverses later splits so historical price gates see the traded price.",
        ],
        "core_top5": sleeve_metrics(equity_curve=core_curve, trades=core_trades, exposures=core_exposures, turnovers=core_turnovers),
        "emerging_leaders": sleeve_metrics(equity_curve=emerging_curve, trades=emerging_trades, exposures=emerging_exposures, turnovers=emerging_turnovers),
        "spy": spy_metrics,
        "core_picks": core_picks_log,
        "emerging_picks": emerging_picks_log,
        "core_trades": core_trades,
        "emerging_trades": emerging_trades,
        "equity_curves": {"core_top5": core_curve, "emerging_leaders": emerging_curve, "spy": spy_curve},
    }


def _load_all_histories(cache_dir: Path, tickers: list[str]) -> dict[str, dict[str, Any]]:
    loaded = {}
    for ticker in tickers:
        payload = load_cached_history(cache_dir, ticker)
        if payload.get("price_history"):
            loaded[ticker] = payload
    return loaded


def _write_pit_caches(pit_dir: Path, histories: dict[str, dict[str, Any]], as_of: str, universe: dict[str, list[str]]) -> None:
    cache_dir = pit_dir / "provider_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    constituents = []
    bundled = json.loads(Path("projects/alphahunter/nightly/config/sp500_constituents_bundled.json").read_text(encoding="utf-8"))
    by_ticker = {str(row.get("symbol") or "").upper(): row for row in bundled.get("constituents", [])}
    for ticker, payload in histories.items():
        sliced = slice_history(payload.get("price_history") or [], as_of)
        if not sliced:
            continue
        last = sliced[-1]
        # Use unadjusted closes so later splits do not leak into historical price gates.
        pit_history = []
        for row in sliced:
            item = dict(row)
            raw_close = item.get("close")
            if raw_close is not None:
                item["adjusted_close"] = raw_close
            pit_history.append(item)
        cache_payload = {
            "data": {
                "ticker": ticker,
                "company_name": payload.get("company_name") or ticker,
                "sector": payload.get("sector") or (by_ticker.get(ticker) or {}).get("sector") or "Unknown",
                "industry": payload.get("industry") or (by_ticker.get(ticker) or {}).get("industry") or "",
                "latest_price": last.get("close") or last.get("adjusted_close"),
                "market_cap": payload.get("market_cap"),
                "price_history": pit_history,
            }
        }
        (cache_dir / f"canonical_{ticker}_all.json").write_text(json.dumps(cache_payload), encoding="utf-8")
        if ticker in set(universe["sp500"]):
            meta = by_ticker.get(ticker) or {}
            constituents.append(
                {
                    "symbol": ticker,
                    "name": meta.get("name") or payload.get("company_name") or ticker,
                    "sector": meta.get("sector") or payload.get("sector") or "Unknown",
                    "industry": meta.get("industry") or "",
                }
            )
    (pit_dir / "sp500_constituents_cache.json").write_text(json.dumps({"constituents": constituents, "source": "bundled_current"}), encoding="utf-8")
    clear_provider_cache_memo()


def _select_as_of(pit_dir: Path, as_of: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cache_dir = pit_dir / "provider_cache"
    core_config = load_core_watchlist_config()
    core_config["input_files"] = {
        **core_config.get("input_files", {}),
        "cached_sp500_constituents_json": str(pit_dir / "sp500_constituents_cache.json"),
        "previous_core_watchlist_json": str(pit_dir / "previous_core.json"),
        "provider_cache_dir": str(cache_dir),
        "technical_signals_json": str(pit_dir / "missing_technical.json"),
    }
    core_config.setdefault("turnover_control", {})["enabled"] = False
    core_payload = build_core_watchlist(core_config)
    core_path = pit_dir / "core.json"
    core_path.write_text(json.dumps(core_payload), encoding="utf-8")
    emerging_config = {
        "input_files": {
            "core_watchlist_json": str(core_path),
            "cached_sp500_constituents_json": str(pit_dir / "sp500_constituents_cache.json"),
            "provider_cache_dir": str(cache_dir),
            "analysis_universe_json": str(pit_dir / "analysis.json"),
            "research_plans_json": str(pit_dir / "missing_plans.json"),
            "technical_signals_json": str(pit_dir / "missing_technical.json"),
            "directional_signals_json": str(pit_dir / "missing_signals.json"),
            "freshness_json": str(pit_dir / "missing_freshness.json"),
        },
        "universe": {
            "primary": "market",
            "include_sp500": False,
            "include_existing_broad_universe": True,
            "minimum_price": 3,
            "minimum_market_cap": 500_000_000,
            "minimum_average_dollar_volume_20d": 10_000_000,
            "minimum_price_history_days": 60,
        },
        "selection": {"top_n": 5, "candidate_pool_size": 100, "max_candidate_pool_size": 300},
    }
    context = load_emerging_context(emerging_config, universe="market")
    write_analysis_universe(list(core_payload.get("selected") or []) + list(context.get("core_rows") or []), path=pit_dir / "analysis.json")
    top5 = select_sp500_top5(
        top_n=5,
        inputs={
            "core_watchlist_json": str(core_path),
            "research_plans_json": str(pit_dir / "missing_plans.json"),
            "directional_signals_json": str(pit_dir / "missing_signals.json"),
            "technical_signals_json": str(pit_dir / "missing_technical.json"),
            "freshness_json": str(pit_dir / "missing_freshness.json"),
        },
        output_dir=pit_dir / "top5",
    )
    emerging = select_emerging_leaders(emerging_config, top_n=5, universe="market")
    core_rows = []
    for item in top5.get("top5") or []:
        core_rows.append(
            {
                "ticker": item.get("ticker"),
                "plan_status": item.get("plan_status"),
                "ideal_entry_low": _entry_low(item),
                "ideal_entry_high": _entry_high(item),
                "trigger_price": item.get("trigger_price"),
                "target_1": item.get("target_1"),
                "target_2": item.get("target_2"),
                "invalidation": item.get("invalidation"),
            }
        )
    emerging_rows = []
    for item in emerging.get("emerging_leaders") or []:
        emerging_rows.append(
            {
                "ticker": item.get("ticker"),
                "plan_status": item.get("pre_breakout_stage") or item.get("setup_type"),
                "pre_breakout_stage": item.get("pre_breakout_stage"),
                "ideal_entry_low": item.get("ideal_entry_low"),
                "ideal_entry_high": item.get("ideal_entry_high"),
                "trigger_price": item.get("trigger_price") or item.get("breakout_level"),
                "breakout_level": item.get("breakout_level"),
                "target_1": item.get("target_1"),
                "target_2": item.get("target_2"),
                "invalidation": item.get("invalidation_level") or item.get("invalidation"),
            }
        )
    return core_rows, emerging_rows


def _apply_sleeve(
    value: float,
    picks: list[dict[str, Any]],
    histories: dict[str, dict[str, Any]],
    as_of: str,
    *,
    until_date: str | None = None,
) -> tuple[float, list[dict[str, Any]], float]:
    trades = []
    returns = []
    for pick in picks:
        ticker = str(pick.get("ticker") or "").upper()
        history = _unadjusted_history((histories.get(ticker) or {}).get("price_history") or [])
        trade = simulate_trade(pick, history, as_of=as_of, until_date=until_date)
        if not trade:
            continue
        trades.append(trade)
        returns.append(float(trade["return_pct"]))
    if not returns:
        return value, trades, 0.0
    sleeve_return = sum(returns) / max(len(picks), 1)
    return value * (1.0 + sleeve_return), trades, len(returns) / max(len(picks), 1)


def _unadjusted_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in history:
        item = dict(row)
        if item.get("close") is not None:
            item["adjusted_close"] = item["close"]
        rows.append(item)
    return rows


def _spy_mark(value: float, spy_by_date: dict[str, dict[str, Any]], start: str, end: str) -> float:
    start_row = spy_by_date.get(start) or {}
    end_row = spy_by_date.get(end) or {}
    start_px = float(start_row.get("close") or start_row.get("adjusted_close") or 0)
    end_px = float(end_row.get("close") or end_row.get("adjusted_close") or 0)
    if start_px and end_px:
        return value * (end_px / start_px)
    return value


def _next_session_date(history: list[dict[str, Any]], as_of: str) -> str | None:
    for row in history:
        date = str(row.get("date") or "")[:10]
        if date > as_of:
            return date
    return None


def _entry_low(item: dict[str, Any]) -> float | None:
    zone = str(item.get("entry_zone") or "")
    parts = [part.replace("$", "").strip() for part in zone.split("-")]
    try:
        return float(parts[0]) if parts and parts[0] else None
    except ValueError:
        return None


def _entry_high(item: dict[str, Any]) -> float | None:
    zone = str(item.get("entry_zone") or "")
    parts = [part.replace("$", "").strip() for part in zone.split("-")]
    try:
        return float(parts[1]) if len(parts) > 1 else None
    except ValueError:
        return None
