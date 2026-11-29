"""Local-only relative strength analysis for research setup cards."""

from __future__ import annotations

from statistics import median
from typing import Any

from .price_history_loader import load_price_history_bundle


SECTOR_ETFS = {
    "Information Technology": "XLK",
    "Health Care": "XLV",
    "Financials": "XLF",
    "Consumer Discretionary": "XLY",
    "Communication Services": "XLC",
    "Industrials": "XLI",
    "Consumer Staples": "XLP",
    "Energy": "XLE",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Materials": "XLB",
}


def apply_relative_strength(card: dict[str, Any], records: list[dict[str, Any]], sector: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    updated = dict(card)
    stock_20 = _window_return(records, 20)
    stock_63 = _window_return(records, 63)
    spy_bundle = load_price_history_bundle("SPY", {"ticker": "SPY"}, config)
    spy_20 = _window_return(spy_bundle.records, 20)
    spy_63 = _window_return(spy_bundle.records, 63)
    sector_name = str(sector.get("sector_group") or sector.get("sector") or "")
    sector_symbol = SECTOR_ETFS.get(sector_name)
    sector_20 = sector_63 = None
    sources: dict[str, str] = {}
    warnings: list[str] = []
    if spy_20 is not None or spy_63 is not None:
        sources["market"] = "SPY local price history"
    else:
        warnings.append("SPY benchmark history unavailable locally.")
    if sector_symbol:
        sector_bundle = load_price_history_bundle(sector_symbol, {"ticker": sector_symbol}, config)
        sector_20 = _window_return(sector_bundle.records, 20)
        sector_63 = _window_return(sector_bundle.records, 63)
        if sector_20 is not None or sector_63 is not None:
            sources["sector"] = f"{sector_symbol} local price history"
        else:
            warnings.append(f"{sector_symbol} sector benchmark history unavailable locally.")
    if stock_20 is None and stock_63 is None:
        label = "Unknown"
        score = None
        bullets = ["Stock return history is unavailable for relative strength."]
    elif spy_20 is None and spy_63 is None and sector_20 is None and sector_63 is None:
        label = "Unknown"
        score = None
        bullets = ["Relative strength benchmark data is unavailable locally."]
    else:
        rs_spy_20 = _diff(stock_20, spy_20)
        rs_spy_63 = _diff(stock_63, spy_63)
        rs_sector_20 = _diff(stock_20, sector_20)
        rs_sector_63 = _diff(stock_63, sector_63)
        positives = sum(1 for value in (rs_spy_20, rs_spy_63, rs_sector_20, rs_sector_63) if value is not None and value > 2)
        negatives = sum(1 for value in (rs_spy_20, rs_spy_63, rs_sector_20, rs_sector_63) if value is not None and value < -2)
        if positives >= 3:
            label = "Leader"
            score = 90.0
        elif positives >= 1 and positives >= negatives:
            label = "Outperforming"
            score = 72.0
        elif negatives >= 2:
            label = "Lagging"
            score = 30.0
        else:
            label = "Neutral"
            score = 50.0
        bullets = _bullets(label, rs_spy_20, rs_spy_63, rs_sector_20, rs_sector_63)
        updated["relative_strength_vs_spy_20d"] = _round(rs_spy_20)
        updated["relative_strength_vs_spy_63d"] = _round(rs_spy_63)
        updated["relative_strength_vs_sector_20d"] = _round(rs_sector_20)
        updated["relative_strength_vs_sector_63d"] = _round(rs_sector_63)
    updated["stock_return_20d"] = _round(stock_20)
    updated["stock_return_63d"] = _round(stock_63)
    updated["spy_return_20d"] = _round(spy_20)
    updated["spy_return_63d"] = _round(spy_63)
    updated["sector_return_20d"] = _round(sector_20)
    updated["sector_return_63d"] = _round(sector_63)
    updated["sector_percentile_rank"] = None
    updated["relative_strength_label"] = label
    updated["relative_strength_score"] = score
    updated["relative_strength_bullets"] = bullets
    updated["benchmark_sources"] = sources
    updated["missing_benchmark_warnings"] = warnings
    return updated


def sector_peer_percentile(stock_return: float | None, peer_returns: list[float]) -> float | None:
    if stock_return is None or not peer_returns:
        return None
    clean = sorted(peer_returns)
    below = sum(1 for value in clean if value <= stock_return)
    return round((below / len(clean)) * 100, 2)


def peer_median_return(peer_returns: list[float]) -> float | None:
    return round(median(peer_returns), 2) if peer_returns else None


def _window_return(records: list[dict[str, Any]], days: int) -> float | None:
    if len(records) <= days:
        return None
    start = _num(records[-days - 1].get("close"))
    end = _num(records[-1].get("close"))
    if start is None or end is None or start <= 0:
        return None
    return ((end - start) / start) * 100


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _bullets(label: str, spy_20: float | None, spy_63: float | None, sector_20: float | None, sector_63: float | None) -> list[str]:
    bullets = [f"Relative strength is {label.lower()}."]
    if spy_20 is not None:
        bullets.append(f"20-day performance vs SPY: {spy_20:+.1f} percentage points.")
    if spy_63 is not None:
        bullets.append(f"63-day performance vs SPY: {spy_63:+.1f} percentage points.")
    if sector_20 is not None:
        bullets.append(f"20-day performance vs sector: {sector_20:+.1f} percentage points.")
    if sector_63 is not None:
        bullets.append(f"63-day performance vs sector: {sector_63:+.1f} percentage points.")
    return bullets[:4]


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Any) -> float | None:
    number = _num(value)
    return None if number is None else round(number, 2)
