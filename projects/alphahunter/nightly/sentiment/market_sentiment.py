"""Market sentiment computation."""

from __future__ import annotations

from typing import Any

from .sentiment_provider_router import fetch_history, market_date, now_utc
from .sentiment_score import above_sma, clamp_score, market_action, market_label, pct_return, trend_component
from .sentiment_types import MarketSentimentSnapshot


def compute_market_sentiment(*, run_id: str, provider_mode: str = "live", provider: str = "auto") -> MarketSentimentSnapshot:
    histories = {symbol: fetch_history(symbol, provider_mode=provider_mode) for symbol in ("SPY", "QQQ", "IWM", "DIA", "^VIX")}
    spy = histories["SPY"].get("closes") or []
    qqq = histories["QQQ"].get("closes") or []
    iwm = histories["IWM"].get("closes") or []
    dia = histories["DIA"].get("closes") or []
    vix = histories["^VIX"].get("closes") or []
    warnings = [warning for item in histories.values() for warning in item.get("warnings", [])]
    sufficient = len(spy) >= 50 and len(qqq) >= 20
    if not sufficient:
        return MarketSentimentSnapshot(
            run_id=run_id,
            generated_at=now_utc(),
            trading_session="regular_or_latest",
            market_date=market_date(),
            provider_mode=provider_mode,
            quote_provider=_providers(histories),
            data_freshness=_freshness(histories),
            market_regime_label="Unknown",
            market_action="allow_with_warning",
            warnings=warnings + ["insufficient_market_history_for_sentiment"],
        )
    spy_trend = trend_component(spy)
    qqq_trend = trend_component(qqq)
    iwm_trend = trend_component(iwm) if len(iwm) >= 50 else 0.0
    dia_trend = trend_component(dia) if len(dia) >= 50 else 0.0
    trend_score = clamp_score((spy_trend * 0.45) + (qqq_trend * 0.3) + (iwm_trend * 0.15) + (dia_trend * 0.10))
    risk_on = _risk_on_score(spy, qqq, iwm)
    volatility = _volatility_score(vix)
    breadth = _breadth_proxy([spy, qqq, iwm, dia])
    headline = 0.0
    score = clamp_score((trend_score * 0.35) + (breadth * 0.25) + (volatility * 0.20) + (risk_on * 0.10) + (headline * 0.10))
    label = market_label(score)
    return MarketSentimentSnapshot(
        run_id=run_id,
        generated_at=now_utc(),
        trading_session="regular_or_latest",
        market_date=market_date(),
        provider_mode=provider_mode,
        quote_provider=_providers(histories),
        data_freshness=_freshness(histories),
        spy_price=spy[-1],
        spy_return_1d=pct_return(spy, 1),
        spy_return_5d=pct_return(spy, 5),
        spy_return_20d=pct_return(spy, 20),
        qqq_return_1d=pct_return(qqq, 1),
        qqq_return_5d=pct_return(qqq, 5),
        qqq_return_20d=pct_return(qqq, 20),
        iwm_return_1d=pct_return(iwm, 1),
        iwm_return_5d=pct_return(iwm, 5),
        dia_return_1d=pct_return(dia, 1),
        spy_above_sma20=above_sma(spy, 20),
        spy_above_sma50=above_sma(spy, 50),
        spy_above_sma200=above_sma(spy, 200),
        qqq_above_sma20=above_sma(qqq, 20),
        qqq_above_sma50=above_sma(qqq, 50),
        qqq_above_sma200=above_sma(qqq, 200),
        iwm_above_sma20=above_sma(iwm, 20),
        iwm_above_sma50=above_sma(iwm, 50),
        vix_level=vix[-1] if vix else None,
        vix_change_1d=pct_return(vix, 1) if len(vix) > 2 else None,
        vix_change_5d=pct_return(vix, 5) if len(vix) > 6 else None,
        market_breadth_score=breadth,
        risk_on_score=risk_on,
        volatility_score=volatility,
        macro_score=0.0,
        headline_score=headline,
        market_sentiment_score=score,
        market_regime_label=label,
        market_action=market_action(label),
        confidence="high" if len(spy) >= 200 and len(qqq) >= 200 else "medium",
        warnings=warnings,
    )


def _risk_on_score(spy: list[float], qqq: list[float], iwm: list[float]) -> float:
    score = 0.0
    for comparison in (qqq, iwm):
        if len(comparison) < 21 or len(spy) < 21:
            continue
        spread = (pct_return(comparison, 20) or 0.0) - (pct_return(spy, 20) or 0.0)
        score += max(-35.0, min(35.0, spread * 8.0))
    return clamp_score(score)


def _volatility_score(vix: list[float]) -> float:
    if not vix:
        return 0.0
    level = vix[-1]
    score = 35.0 if level < 16 else 10.0 if level < 22 else -25.0 if level < 32 else -70.0
    change_5d = pct_return(vix, 5) or 0.0
    score -= max(-25.0, min(25.0, change_5d))
    return clamp_score(score)


def _breadth_proxy(histories: list[list[float]]) -> float:
    checks = []
    for values in histories:
        if len(values) >= 50:
            checks.append(bool(above_sma(values, 20)) + bool(above_sma(values, 50)))
    if not checks:
        return 0.0
    ratio = sum(checks) / (len(checks) * 2)
    return clamp_score((ratio - 0.5) * 200.0)


def _providers(histories: dict[str, dict[str, Any]]) -> str:
    return ",".join(sorted({str(item.get("provider") or "unknown") for item in histories.values()}))


def _freshness(histories: dict[str, dict[str, Any]]) -> str:
    values = {str(item.get("freshness") or "unknown") for item in histories.values()}
    if "fresh" in values:
        return "fresh"
    if "fresh_cache" in values:
        return "fresh_cache"
    if "stale_cache" in values:
        return "stale_cache"
    if "stale" in values:
        return "stale"
    return "unavailable"
