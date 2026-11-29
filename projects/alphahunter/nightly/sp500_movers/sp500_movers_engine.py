"""Local-only S&P 500 top movers engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from ..config import resolve_path
from .sp500_movers_types import SP500Mover


DEFAULT_OUTPUT_DIR = "projects/alphahunter/output/nightly/sp500_movers"
DEFAULT_CORE_WATCHLIST_JSON = "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json"
DEFAULT_LIVE_SP500_GAINERS_JSON = "projects/alphahunter/output/nightly/live_gainers/latest_sp500_gainers.json"


def build_sp500_movers(config: dict[str, Any] | None = None, *, count: int = 5) -> dict[str, Any]:
    config = config or {}
    generated_at = _utc_now()
    core_path = resolve_path(config.get("core_watchlist_json", DEFAULT_CORE_WATCHLIST_JSON))
    include_live_gainers = bool(config.get("include_live_gainers", False))
    live_gainers_path = resolve_path(config.get("live_sp500_gainers_json", DEFAULT_LIVE_SP500_GAINERS_JSON))
    warnings: list[str] = []
    errors: list[str] = []
    core_payload = _load_json(core_path, warnings, errors)
    rows = core_payload.get("selected") if isinstance(core_payload.get("selected"), list) else core_payload.get("records", [])
    movers: list[SP500Mover] = []
    live_payload = _load_json(live_gainers_path, warnings, []) if include_live_gainers and live_gainers_path.exists() else {}
    live_rows = live_payload.get("gainers", []) if isinstance(live_payload.get("gainers"), list) else []
    for row in live_rows:
        if not isinstance(row, dict):
            continue
        mover = _mover_from_live_gainer(row, source_path=live_gainers_path)
        if mover:
            movers.append(mover)
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        mover = _mover_from_core_record(row)
        if mover:
            movers.append(mover)
        elif row.get("ticker"):
            warnings.append(f"{row.get('ticker')}: missing local OHLCV for mover ranking")
    movers = _dedupe_movers(movers)
    movers.sort(key=lambda item: item.mover_score, reverse=True)
    for rank, mover in enumerate(movers[:count], start=1):
        mover.rank = rank
    selected = [mover.to_dict() for mover in movers[:count]]
    payload = {
        "generated_at": generated_at,
        "mode": "sp500_top_movers",
        "top_movers_requested": count,
        "candidates_considered": len(movers),
        "movers_selected": len(selected),
        "movers": selected,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "summary": {
            "generated_at": generated_at,
            "mode": "sp500_top_movers",
            "top_movers_requested": count,
            "candidates_considered": len(movers),
            "movers_selected": len(selected),
            "movers_tickers": [item.get("ticker") for item in selected],
            "live_gainers_source": str(live_gainers_path) if live_rows else None,
            "live_gainers_considered": len(live_rows),
            "live_gainers_selected": [item.get("ticker") for item in selected if "live_sp500_gainers_json" in (item.get("source_paths") or {})],
            "provider_calls_made": 0,
            "fmp_calls_made": 0,
            "local_only_mode": True,
            "warning_count": len(warnings),
            "error_count": len(errors),
            "warnings": warnings,
            "errors": errors,
        },
        "warnings": warnings,
        "errors": errors,
    }
    return payload


def _mover_from_live_gainer(row: dict[str, Any], *, source_path: Path) -> SP500Mover | None:
    if not row.get("eligible_for_sp500_movers") and not row.get("sp500_member"):
        return None
    ticker = str(row.get("ticker") or "").upper()
    current = _number(row.get("current_price"))
    previous_close = _number(row.get("previous_close"))
    percent_change = _number(row.get("percent_change"))
    if not ticker or current is None or percent_change is None:
        return None
    volume = _number(row.get("volume"))
    dollar_volume = _number(row.get("dollar_volume")) or (current * volume if volume is not None else None)
    relative_volume = _number(row.get("relative_volume"))
    high = _number(row.get("intraday_high")) or current
    low = _number(row.get("intraday_low")) or current
    day_midpoint = ((high + low) / 2.0) if high is not None and low is not None else None
    if percent_change < 0:
        follow_candidates = [value for value in (current, low, day_midpoint) if value is not None]
        fade_candidates = [value for value in (previous_close, day_midpoint, high) if value is not None]
        follow_through_level = min(follow_candidates) if follow_candidates else current
        fade_level = max(fade_candidates) if fade_candidates else previous_close
    else:
        follow_candidates = [value for value in (current, high, day_midpoint) if value is not None]
        fade_candidates = [value for value in (previous_close, day_midpoint, low) if value is not None]
        follow_through_level = max(follow_candidates) if follow_candidates else current
        fade_level = min(fade_candidates) if fade_candidates else previous_close
    volume_label = _volume_label(relative_volume)
    score = _live_mover_score(percent_change, relative_volume, dollar_volume, row.get("catalyst_headline"), row.get("freshness_status"))
    if percent_change < 0:
        next_checks = [
            f"Follow-through watch: breaks or holds below {_money(follow_through_level)} with volume still above normal.",
            f"Fade/reclaim watch: reclaims {_money(fade_level)}.",
            "Recheck after 1-3 trading days; movers are informational and are not automatically picks.",
        ]
    else:
        next_checks = [
            f"Follow-through watch: holds above {_money(follow_through_level)} with volume still above normal.",
            f"Fade watch: gives back the move below {_money(fade_level)}.",
            "Recheck after 1-3 trading days; movers are informational and are not automatically picks.",
        ]
    reason = str(row.get("catalyst_headline") or "") or _move_reason(percent_change, relative_volume, None, volume_label)
    return SP500Mover(
        rank=None,
        ticker=ticker,
        company_name=str(row.get("company_name") or ticker),
        sector=str(row.get("sector") or "Unknown"),
        current_price=round(current, 2),
        previous_close=round(previous_close, 2) if previous_close is not None else None,
        percent_change_1d=round(percent_change, 2),
        dollar_volume=round(dollar_volume, 2) if dollar_volume is not None else None,
        relative_volume=round(relative_volume, 2) if relative_volume is not None else None,
        atr_move=None,
        volume_confirmation=volume_label,
        close_location=None,
        mover_score=round(score, 2),
        mover_type="Live Market Gainer",
        move_reason=reason,
        mover_time_window="1-3 trading days",
        follow_through_watch_level=round(follow_through_level, 2) if follow_through_level is not None else None,
        fade_watch_level=round(fade_level, 2) if fade_level is not None else None,
        mover_next_check_bullets=next_checks,
        data_freshness=str(row.get("freshness_status") or "live gainer data"),
        source_paths={"live_sp500_gainers_json": str(source_path)},
    )


def _mover_from_core_record(row: dict[str, Any]) -> SP500Mover | None:
    ticker = str(row.get("ticker") or "").upper()
    cache_path = str((row.get("source_paths") or {}).get("provider_cache") or "")
    if not ticker or not cache_path:
        return None
    path = resolve_path(cache_path)
    if not path.exists():
        return None
    payload = _load_json(path, [], {})
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    history = data.get("price_history", []) if isinstance(data, dict) and isinstance(data.get("price_history"), list) else []
    history = sorted([item for item in history if isinstance(item, dict)], key=lambda item: str(item.get("date", "")))
    if len(history) < 21:
        return None
    latest = history[-1]
    previous = history[-2]
    current = _price(latest)
    previous_close = _price(previous)
    volume = _number(latest.get("volume"))
    high = _number(latest.get("high"))
    low = _number(latest.get("low"))
    if current is None or previous_close in {None, 0} or volume is None:
        return None
    percent_change = (current - previous_close) / previous_close * 100.0
    dollar_volume = current * volume
    volumes = [_number(item.get("volume")) for item in history[-21:-1]]
    volumes = [value for value in volumes if value is not None and value > 0]
    relative_volume = volume / median(volumes) if volumes else None
    atr = _atr(history[-15:])
    atr_move = abs(current - previous_close) / atr if atr and atr > 0 else None
    close_location = ((current - low) / (high - low) * 100.0) if high is not None and low is not None and high > low else None
    day_midpoint = ((high + low) / 2.0) if high is not None and low is not None else None
    if percent_change < 0:
        follow_candidates = [value for value in (current, low, day_midpoint) if value is not None]
        fade_candidates = [value for value in (previous_close, day_midpoint, high) if value is not None]
        follow_through_level = min(follow_candidates) if follow_candidates else current
        fade_level = max(fade_candidates) if fade_candidates else previous_close
    else:
        follow_candidates = [value for value in (current, high, day_midpoint) if value is not None]
        fade_candidates = [value for value in (previous_close, day_midpoint, low) if value is not None]
        follow_through_level = max(follow_candidates) if follow_candidates else current
        fade_level = min(fade_candidates) if fade_candidates else previous_close
    volume_label = _volume_label(relative_volume)
    mover_type = _mover_type(percent_change, relative_volume, atr_move, close_location)
    score = _mover_score(percent_change, relative_volume, dollar_volume, atr_move, close_location, volume_label)
    reason = _move_reason(percent_change, relative_volume, atr_move, volume_label)
    if percent_change < 0:
        next_checks = [
            f"Follow-through watch: breaks or holds below {_money(follow_through_level)} with volume still above normal.",
            f"Fade/reclaim watch: reclaims {_money(fade_level)}.",
            "Recheck after 1-3 trading days; movers are informational and are not automatically picks.",
        ]
    else:
        next_checks = [
            f"Follow-through watch: holds above {_money(follow_through_level)} with volume still above normal.",
            f"Fade watch: gives back the move below {_money(fade_level)}.",
            "Recheck after 1-3 trading days; movers are informational and are not automatically picks.",
        ]
    return SP500Mover(
        rank=None,
        ticker=ticker,
        company_name=str(row.get("company_name") or data.get("company_name") or ""),
        sector=str(row.get("sector") or data.get("sector") or "Unknown"),
        current_price=round(current, 2),
        previous_close=round(previous_close, 2),
        percent_change_1d=round(percent_change, 2),
        dollar_volume=round(dollar_volume, 2),
        relative_volume=round(relative_volume, 2) if relative_volume is not None else None,
        atr_move=round(atr_move, 2) if atr_move is not None else None,
        volume_confirmation=volume_label,
        close_location=round(close_location, 1) if close_location is not None else None,
        mover_score=round(score, 2),
        mover_type=mover_type,
        move_reason=reason,
        mover_time_window="1-3 trading days",
        follow_through_watch_level=round(follow_through_level, 2) if follow_through_level is not None else None,
        fade_watch_level=round(fade_level, 2) if fade_level is not None else None,
        mover_next_check_bullets=next_checks,
        data_freshness="saved provider data",
        source_paths={"provider_cache": str(path)},
    )


def _mover_score(percent_change: float, relative_volume: float | None, dollar_volume: float, atr_move: float | None, close_location: float | None, volume_label: str) -> float:
    abs_move_score = min(100.0, abs(percent_change) * 12.0)
    rel_volume_score = min(100.0, (relative_volume or 0) * 35.0)
    dollar_volume_score = min(100.0, dollar_volume / 50_000_000.0)
    atr_score = min(100.0, (atr_move or 0) * 45.0)
    close_score = abs((close_location if close_location is not None else 50.0) - 50.0) * 2.0
    volume_confirmation_score = {"Strong": 90.0, "Positive": 70.0, "Mixed": 45.0, "Weak": 20.0, "Unknown": 0.0}.get(volume_label, 0.0)
    return (
        abs_move_score * 0.25
        + rel_volume_score * 0.20
        + dollar_volume_score * 0.15
        + atr_score * 0.20
        + close_score * 0.10
        + volume_confirmation_score * 0.10
    )


def _live_mover_score(percent_change: float, relative_volume: float | None, dollar_volume: float | None, catalyst: Any, freshness: Any) -> float:
    percent_change_score = min(100.0, max(0.0, abs(percent_change) * 4.0))
    relative_volume_score = min(100.0, max(0.0, (relative_volume or 0.0) * 30.0))
    dollar_volume_score = min(100.0, max(0.0, (dollar_volume or 0.0) / 50_000_000.0))
    atr_move_score = percent_change_score
    catalyst_score = 90.0 if str(catalyst or "").strip() else 45.0
    freshness_score = 100.0 if str(freshness or "").lower() == "live" else 65.0
    return (
        percent_change_score * 0.30
        + relative_volume_score * 0.20
        + dollar_volume_score * 0.15
        + atr_move_score * 0.15
        + catalyst_score * 0.10
        + freshness_score * 0.10
    )


def _dedupe_movers(movers: list[SP500Mover]) -> list[SP500Mover]:
    by_ticker: dict[str, SP500Mover] = {}
    for mover in movers:
        current = by_ticker.get(mover.ticker)
        if current is None or mover.mover_score > current.mover_score:
            by_ticker[mover.ticker] = mover
    return list(by_ticker.values())


def _mover_type(percent_change: float, relative_volume: float | None, atr_move: float | None, close_location: float | None) -> str:
    rv = relative_volume or 0
    atr = atr_move or 0
    close = close_location if close_location is not None else 50
    if percent_change >= 2 and rv >= 1.5 and close >= 65:
        return "Upside Volume Breakout"
    if percent_change <= -2 and rv >= 1.5 and close <= 35:
        return "Downside Volume Breakdown"
    if percent_change >= 1.5 and atr >= 1:
        return "Gap Up"
    if percent_change <= -1.5 and atr >= 1:
        return "Gap Down"
    if rv >= 1.5 and abs(percent_change) >= 1:
        return "High-Volume Continuation"
    if atr >= 1.5:
        return "High-Volatility Move"
    return "Unusual Volume Watch"


def _move_reason(percent_change: float, relative_volume: float | None, atr_move: float | None, volume_label: str) -> str:
    direction = "up" if percent_change >= 0 else "down"
    rv = f"{relative_volume:.1f}x" if relative_volume is not None else "unknown"
    atr = f"{atr_move:.1f} ATR" if atr_move is not None else "unknown ATR"
    return f"Price moved {direction} {abs(percent_change):.1f}% on {rv} relative volume, equal to {atr}; volume confirmation is {volume_label.lower()}."


def _atr(history: list[dict[str, Any]]) -> float | None:
    if len(history) < 2:
        return None
    ranges: list[float] = []
    previous_close = _price(history[0])
    for row in history[1:]:
        high = _number(row.get("high"))
        low = _number(row.get("low"))
        close = _price(row)
        if high is None or low is None or previous_close is None:
            previous_close = close
            continue
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
        previous_close = close
    return sum(ranges) / len(ranges) if ranges else None


def _price(row: dict[str, Any]) -> float | None:
    return _number(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"))


def _volume_label(relative_volume: float | None) -> str:
    if relative_volume is None:
        return "Unknown"
    if relative_volume >= 2.0:
        return "Strong"
    if relative_volume >= 1.2:
        return "Positive"
    if relative_volume >= 0.8:
        return "Mixed"
    return "Weak"


def _load_json(path: Path, warnings: list[str], errors: Any) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        if isinstance(errors, list):
            errors.append(f"could not load {path}: {type(exc).__name__}")
        elif isinstance(warnings, list):
            warnings.append(f"could not load {path}: {type(exc).__name__}")
        return {}


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _money(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"${number:.2f}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
