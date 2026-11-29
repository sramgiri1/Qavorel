"""Track record scoring from local price history."""

from __future__ import annotations

from typing import Any

from .core_watchlist_types import TrackRecordScore


def score_track_record(price_history: list[dict[str, Any]], config: dict[str, Any]) -> TrackRecordScore:
    closes = [_close(row) for row in sorted(price_history, key=lambda item: str(item.get("date", "")))]
    closes = [close for close in closes if close is not None and close > 0]
    warnings: list[str] = []
    if len(closes) < 60:
        return TrackRecordScore(score=0.0, warnings=["insufficient local price history for track record scoring"])
    ret1 = _return(closes, 252)
    ret3 = _return(closes, 756)
    ret5 = _return(closes, 1260)
    dd3 = _max_drawdown(closes[-756:])
    dd5 = _max_drawdown(closes[-1260:])
    vol = _volatility(closes[-252:])
    years = round(len(closes) / 252, 2)
    preferred = float(config.get("eligibility", {}).get("preferred_price_history_days", 1260))
    completeness = max(0.0, min(1.0, len(closes) / preferred)) if preferred else 0.0
    score = 0.0
    score += _positive_return_score(ret5 if ret5 is not None else ret3) * 35
    score += _positive_return_score(ret1) * 10
    score += _drawdown_score(dd5 if dd5 is not None else dd3) * 20
    score += _vol_adjusted_score(ret1, vol) * 15
    score += completeness * 20
    if years < 3:
        warnings.append("local price history is below three years")
    return TrackRecordScore(score=round(max(0.0, min(100.0, score)), 2), one_year_return=ret1, three_year_return=ret3, five_year_return=ret5, max_drawdown_3y=dd3, max_drawdown_5y=dd5, volatility_1y=vol, volatility_adjusted_return=(ret1 / vol if ret1 is not None and vol else None), years_of_price_history=years, price_history_completeness=round(completeness, 3), warnings=warnings)


def _close(row: dict[str, Any]) -> float | None:
    value = row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _return(closes: list[float], days: int) -> float | None:
    if len(closes) <= days or closes[-days - 1] == 0:
        return None
    return (closes[-1] / closes[-days - 1]) - 1


def _max_drawdown(closes: list[float]) -> float | None:
    if not closes:
        return None
    peak = closes[0]
    worst = 0.0
    for close in closes:
        peak = max(peak, close)
        worst = min(worst, (close / peak) - 1 if peak else 0.0)
    return worst


def _volatility(closes: list[float]) -> float | None:
    if len(closes) < 3:
        return None
    returns = [(closes[i] / closes[i - 1]) - 1 for i in range(1, len(closes)) if closes[i - 1]]
    if not returns:
        return None
    avg = sum(returns) / len(returns)
    variance = sum((item - avg) ** 2 for item in returns) / len(returns)
    return (variance ** 0.5) * (252 ** 0.5)


def _positive_return_score(value: float | None) -> float:
    if value is None:
        return 0.35
    return max(0.0, min(1.0, (value + 0.2) / 0.8))


def _drawdown_score(value: float | None) -> float:
    if value is None:
        return 0.5
    return max(0.0, min(1.0, 1.0 + value / 0.7))


def _vol_adjusted_score(ret: float | None, vol: float | None) -> float:
    if ret is None or vol is None or vol <= 0:
        return 0.5
    return max(0.0, min(1.0, (ret / vol + 0.5) / 1.5))
