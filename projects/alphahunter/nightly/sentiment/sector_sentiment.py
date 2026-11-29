"""Sector sentiment computation."""

from __future__ import annotations

from .sector_mapping import sector_etf_for, normalize_sector_name
from .sentiment_provider_router import fetch_history, now_utc
from .sentiment_score import above_sma, clamp_score, pct_return, relative_component, sector_action, sector_label, trend_component
from .sentiment_types import MarketSentimentSnapshot, SectorSentimentSnapshot


def compute_sector_sentiment(
    sector_name: str,
    *,
    run_id: str,
    market_snapshot: MarketSentimentSnapshot | None = None,
    provider_mode: str = "live",
) -> SectorSentimentSnapshot:
    sector = normalize_sector_name(sector_name)
    etf = sector_etf_for(sector)
    history = fetch_history(etf, provider_mode=provider_mode)
    spy_history = fetch_history("SPY", provider_mode=provider_mode)
    values = history.get("closes") or []
    spy = spy_history.get("closes") or []
    warnings = list(history.get("warnings", []))
    if sector == "Unknown" or not values or len(values) < 50:
        return SectorSentimentSnapshot(
            run_id=run_id,
            generated_at=now_utc(),
            sector_name=sector,
            sector_etf=etf,
            quote_provider=str(history.get("provider") or "unavailable"),
            data_freshness=str(history.get("freshness") or "unavailable"),
            sector_regime_label="Unknown",
            sector_action="warn",
            warnings=warnings + (["sector_mapping_unknown"] if sector == "Unknown" else ["insufficient_sector_history_for_sentiment"]),
        )
    trend = trend_component(values)
    relative = relative_component(values, spy) if len(spy) >= 50 else 0.0
    volume_confirmation = "confirmed" if (pct_return(values, 5) or 0.0) > 0 else "not_confirmed"
    breadth = 0.0
    news = 0.0
    score = clamp_score((trend * 0.35) + (relative * 0.30) + ((20.0 if volume_confirmation == "confirmed" else -10.0) * 0.15) + (breadth * 0.10) + (news * 0.10))
    label = sector_label(score)
    return SectorSentimentSnapshot(
        run_id=run_id,
        generated_at=now_utc(),
        sector_name=sector,
        sector_etf=etf,
        quote_provider=str(history.get("provider") or "unknown"),
        data_freshness=str(history.get("freshness") or "unknown"),
        etf_price=values[-1] if values else None,
        sector_return_1d=pct_return(values, 1),
        sector_return_5d=pct_return(values, 5),
        sector_return_20d=pct_return(values, 20),
        sector_vs_spy_1d=_spread(values, spy, 1),
        sector_vs_spy_5d=_spread(values, spy, 5),
        sector_vs_spy_20d=_spread(values, spy, 20),
        sector_above_sma20=above_sma(values, 20),
        sector_above_sma50=above_sma(values, 50),
        sector_above_sma200=above_sma(values, 200),
        sector_volume_confirmation=volume_confirmation,
        sector_breadth_score=breadth,
        sector_news_score=news,
        sector_sentiment_score=score,
        sector_regime_label=label,
        sector_action=sector_action(label),
        confidence="high" if len(values) >= 200 else "medium",
        warnings=warnings,
    )


def _spread(values: list[float], benchmark: list[float], period: int) -> float | None:
    first = pct_return(values, period)
    second = pct_return(benchmark, period)
    if first is None or second is None:
        return None
    return round(first - second, 2)
