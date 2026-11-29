"""Data loading for single ticker analysis."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .ticker_analysis_types import TickerAnalysisRequest, TickerDataBundle
from .ticker_event_date_validation import apply_event_date_validation
from .ticker_resolver import merge_provider_identity, resolve_ticker
from .ticker_valuation_sanitizer import sanitize_valuation_metrics


def load_ticker_data(request: TickerAnalysisRequest) -> TickerDataBundle:
    resolution = resolve_ticker(request.input_text)
    bundle = TickerDataBundle(resolution=resolution)
    if resolution.errors:
        bundle.errors.extend(resolution.errors)
        return bundle
    try:
        import yfinance as yf  # type: ignore
    except Exception as exc:
        bundle.errors.append(f"yfinance unavailable: {type(exc).__name__}: {exc}")
        return bundle
    ticker = yf.Ticker(resolution.resolved_symbol)
    info: dict[str, Any] = {}
    try:
        info = dict(ticker.get_info() or {})
    except Exception as exc:
        bundle.warnings.append(f"fundamental metadata unavailable: {type(exc).__name__}")
    merge_provider_identity(resolution, info)
    bundle.quote = _quote_from_yfinance(ticker, info, request.seed_price)
    bundle.fundamentals = sanitize_valuation_metrics(_fundamentals_from_info(info)) if request.include_fundamentals else {"status": "disabled"}
    bundle.analyst_forecasts = _analyst_from_info(info, bundle.quote)
    bundle.ownership_profile = _ownership_from_info(info)
    bundle.peer_comparison = _peer_comparison_from_info(info, resolution)
    bundle.earnings_event = apply_event_date_validation(_earnings_from_info(info), generated_at=_now())
    bundle.ohlcv = _history_from_yfinance(ticker, period=request.period, interval=request.interval, warnings=bundle.warnings, errors=bundle.errors)
    bundle.ohlcv_summary = _ohlcv_summary(bundle.ohlcv, provider="yfinance", interval=request.interval)
    if request.include_news:
        bundle.news = _news_from_yfinance(ticker)
    else:
        bundle.news = {"status": "disabled", "news_gate_status": "not_checked_disabled", "headlines": []}
    if not bundle.quote.get("current_price"):
        bundle.errors.append("quote missing current price")
    if not bundle.ohlcv:
        bundle.errors.append("OHLCV history unavailable")
    return bundle


def load_history_for_symbol(symbol: str, *, period: str = "1y", interval: str = "1d") -> list[dict[str, Any]]:
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return []
    warnings: list[str] = []
    errors: list[str] = []
    return _history_from_yfinance(yf.Ticker(symbol), period=period, interval=interval, warnings=warnings, errors=errors)


def _quote_from_yfinance(ticker: Any, info: dict[str, Any], seed_price: float | None) -> dict[str, Any]:
    fetched_at = _now()
    fast: Any = None
    try:
        fast = ticker.fast_info
    except Exception:
        fast = {}
    current = _fast_value(fast, "last_price") or _number(info.get("currentPrice")) or _number(info.get("regularMarketPrice")) or seed_price
    previous_close = _fast_value(fast, "previous_close") or info.get("previousClose")
    day_change = (current - previous_close) if current is not None and previous_close else None
    day_change_pct = (day_change / previous_close * 100) if day_change is not None and previous_close else None
    bid = _number(info.get("bid"))
    ask = _number(info.get("ask"))
    spread = None
    spread_bps = None
    if bid is not None and ask is not None and bid > 0 and ask >= bid:
        spread = round(ask - bid, 4)
        mid = (ask + bid) / 2
        spread_bps = round((spread / mid) * 10_000, 2) if mid else None
    return {
        "current_price": _round(current),
        "bid": _round(bid),
        "ask": _round(ask),
        "spread": spread,
        "spread_bps": spread_bps,
        "open": _round(_fast_value(fast, "open") or info.get("open")),
        "high": _round(info.get("dayHigh")),
        "low": _round(info.get("dayLow")),
        "previous_close": _round(previous_close),
        "day_change": _round(day_change),
        "day_change_percent": _round(day_change_pct),
        "after_hours_price": _round(info.get("postMarketPrice")),
        "after_hours_change": _round(info.get("postMarketChange")),
        "after_hours_change_percent": _round(info.get("postMarketChangePercent")),
        "volume": _int(info.get("volume") or _fast_value(fast, "last_volume")),
        "average_volume": _int(info.get("averageVolume") or info.get("averageVolume10days")),
        "market_cap": _int(info.get("marketCap") or _fast_value(fast, "market_cap")),
        "quote_provider": "yfinance",
        "quote_freshness": "fresh",
        "quote_timestamp": fetched_at,
        "seed_price_used": seed_price is not None and current == seed_price,
    }


def _history_from_yfinance(ticker: Any, *, period: str, interval: str, warnings: list[str], errors: list[str]) -> list[dict[str, Any]]:
    try:
        frame = ticker.history(period=period, interval=interval, auto_adjust=False)
    except Exception as exc:
        errors.append(f"OHLCV fetch failed: {type(exc).__name__}: {exc}")
        return []
    if frame is None or getattr(frame, "empty", True):
        return []
    rows: list[dict[str, Any]] = []
    for index, row in frame.iterrows():
        close = _number(row.get("Close"))
        if close is None:
            continue
        rows.append(
            {
                "date": _date_string(index),
                "open": _round(row.get("Open")),
                "high": _round(row.get("High")),
                "low": _round(row.get("Low")),
                "close": _round(close),
                "adj_close": _round(row.get("Adj Close")),
                "volume": _int(row.get("Volume")),
            }
        )
    if len(rows) < 80:
        warnings.append(f"Only {len(rows)} OHLCV bars available; setup confidence is limited.")
    return rows


def _ohlcv_summary(rows: list[dict[str, Any]], *, provider: str, interval: str) -> dict[str, Any]:
    last = rows[-1] if rows else {}
    return {
        "provider": provider if rows else "unavailable",
        "interval": interval,
        "last_bar_date": last.get("date"),
        "bar_count": len(rows),
        "adjustment_status": "raw_and_adjusted_close_available" if rows and any(item.get("adj_close") for item in rows) else "raw_close_only",
        "freshness_status": "fresh" if rows else "unavailable",
    }


def _fundamentals_from_info(info: dict[str, Any]) -> dict[str, Any]:
    if not info:
        return {"status": "unavailable", "provider": "yfinance", "unavailable_reason": "provider metadata unavailable"}
    fields = {
        "market_cap": _int(info.get("marketCap")),
        "enterprise_value": _int(info.get("enterpriseValue")),
        "total_cash": _int(info.get("totalCash")),
        "total_debt": _int(info.get("totalDebt")),
        "net_cash_debt": _net_cash_debt(info),
        "beta": _round(info.get("beta")),
        "revenue_growth": _round(info.get("revenueGrowth")),
        "eps_growth": _round(info.get("earningsGrowth")),
        "total_revenue": _int(info.get("totalRevenue")),
        "forward_eps": _round(info.get("forwardEps")),
        "trailing_eps": _round(info.get("trailingEps")),
        "trailing_pe": _round(info.get("trailingPE")),
        "forward_pe": _round(info.get("forwardPE")),
        "peg": _round(info.get("pegRatio")),
        "price_to_sales": _round(info.get("priceToSalesTrailing12Months")),
        "price_to_book": _round(info.get("priceToBook")),
        "enterprise_to_revenue": _round(info.get("enterpriseToRevenue")),
        "enterprise_to_ebitda": _round(info.get("enterpriseToEbitda")),
        "gross_margin": _round(info.get("grossMargins")),
        "operating_margin": _round(info.get("operatingMargins")),
        "net_margin": _round(info.get("profitMargins")),
        "return_on_equity": _round(info.get("returnOnEquity")),
        "return_on_assets": _round(info.get("returnOnAssets")),
        "debt_to_equity": _round(info.get("debtToEquity")),
        "operating_cash_flow": _int(info.get("operatingCashflow")),
        "free_cash_flow": _int(info.get("freeCashflow")),
        "dividend_yield": _round(info.get("dividendYield")),
        "payout_ratio": _round(info.get("payoutRatio")),
    }
    available = {key: value for key, value in fields.items() if value is not None}
    return {"status": "available" if available else "unavailable", "provider": "yfinance", "freshness": "provider_latest", **fields}


def _analyst_from_info(info: dict[str, Any], quote: dict[str, Any]) -> dict[str, Any]:
    if not info:
        return {"status": "unavailable", "provider": "yfinance", "freshness": "unavailable", "unavailable_reason": "provider metadata unavailable"}
    avg = _round(info.get("targetMeanPrice") or info.get("targetMedianPrice"))
    high = _round(info.get("targetHighPrice"))
    low = _round(info.get("targetLowPrice"))
    current = _number(quote.get("current_price"))
    upside = _round(((avg - current) / current) * 100) if avg is not None and current else None
    fields = {
        "rating_consensus": info.get("recommendationKey"),
        "recommendation_mean": _round(info.get("recommendationMean")),
        "average_price_target": avg,
        "high_price_target": high,
        "low_price_target": low,
        "upside_downside_to_average_pct": upside,
        "number_of_analysts": _int(info.get("numberOfAnalystOpinions")),
        "recent_target_changes": None,
        "recent_upgrades_downgrades": None,
        "eps_forecast": _round(info.get("forwardEps")),
        "revenue_forecast": _int(info.get("revenueEstimate")) if info.get("revenueEstimate") is not None else None,
        "analyst_data_provider": "yfinance",
        "freshness": "provider_latest" if any(value is not None for value in [avg, high, low, info.get("recommendationKey"), info.get("numberOfAnalystOpinions")]) else "unavailable",
    }
    status = "available" if any(value is not None for key, value in fields.items() if key not in {"analyst_data_provider", "freshness"}) else "unavailable"
    if status == "unavailable":
        fields["unavailable_reason"] = "analyst forecast fields unavailable from provider"
    return {"status": status, "provider": "yfinance", **fields}


def _ownership_from_info(info: dict[str, Any]) -> dict[str, Any]:
    if not info:
        return {"status": "unavailable", "provider": "yfinance", "freshness": "unavailable", "unavailable_reason": "provider metadata unavailable"}
    fields = {
        "insider_ownership_pct": _pct(info.get("heldPercentInsiders")),
        "institutional_ownership_pct": _pct(info.get("heldPercentInstitutions")),
        "mutual_fund_ownership_pct": None,
        "public_float": _int(info.get("floatShares")),
        "shares_outstanding": _int(info.get("sharesOutstanding")),
        "short_interest": _int(info.get("sharesShort")),
        "short_interest_ratio": _round(info.get("shortRatio")),
        "short_percent_of_float": _pct(info.get("shortPercentOfFloat")),
        "recent_insider_buys_sells": None,
        "institutional_trend": None,
        "hedge_fund_trend": None,
        "freshness": "provider_latest",
    }
    status = "available" if any(value is not None for key, value in fields.items() if key != "freshness") else "unavailable"
    if status == "unavailable":
        fields["unavailable_reason"] = "ownership fields unavailable from provider"
        fields["freshness"] = "unavailable"
    return {"status": status, "provider": "yfinance", **fields}


def _peer_comparison_from_info(info: dict[str, Any], resolution: Any) -> dict[str, Any]:
    industry = str(info.get("industry") or resolution.industry or "").lower()
    sector = str(info.get("sector") or resolution.sector or "").lower()
    symbol = str(resolution.resolved_symbol or "").upper()
    peer_map = {
        "semiconductor": ["AVGO", "MCHP", "NXPI", "ON", "STM", "AMD", "NVDA", "MRVL"],
        "software": ["MSFT", "ORCL", "CRM", "NOW", "ADBE", "PANW", "CRWD"],
        "consumer electronics": ["AAPL", "SONY", "DELL", "HPQ"],
        "auto": ["TSLA", "GM", "F", "RIVN", "LCID"],
        "internet": ["GOOGL", "META", "AMZN", "NFLX", "SNAP"],
    }
    peers: list[str] = []
    for key, values in peer_map.items():
        if key in industry or key in sector:
            peers = values
            break
    peers = [item for item in peers if item != symbol][:7]
    rows = [
        {
            "peer_ticker": item,
            "company": "Unavailable",
            "price_change": "Unavailable",
            "market_cap": "Unavailable",
            "valuation": "Unavailable",
            "revenue_growth": "Unavailable",
            "profitability": "Unavailable",
            "technical_trend": "Unavailable",
            "relative_strength": "Unavailable",
            "analyst_consensus": "Unavailable",
            "qavorel_score": "Not analyzed in this run",
        }
        for item in peers
    ]
    status = "reference_only" if rows else "unavailable"
    return {
        "status": status,
        "provider": "local_peer_map" if rows else "unavailable",
        "freshness": "reference_only" if rows else "unavailable",
        "peer_source": "same industry/sector local fallback" if rows else "peer map unavailable for this industry",
        "peers": rows,
    }


def _earnings_from_info(info: dict[str, Any]) -> dict[str, Any]:
    next_ts = info.get("earningsTimestamp") or info.get("earningsTimestampStart")
    next_date = datetime.fromtimestamp(float(next_ts), timezone.utc).date().isoformat() if next_ts else None
    risk = "earnings date unavailable"
    if next_date:
        risk = f"next earnings date reported as {next_date}; manual event-risk review required"
    return {
        "next_earnings_date": next_date,
        "provider_returned_date": next_date,
        "report_time": "unknown",
        "recent_earnings_date": None,
        "earnings_risk_label": risk,
        "provider": "yfinance",
    }


def _news_from_yfinance(ticker: Any) -> dict[str, Any]:
    try:
        raw = list(getattr(ticker, "news", []) or [])[:10]
    except Exception as exc:
        return {"status": "unavailable", "provider": "yfinance", "news_gate_status": "unavailable", "unavailable_reason": type(exc).__name__, "headlines": []}
    headlines: list[dict[str, Any]] = []
    severe = 0
    negative = 0
    positive = 0
    for item in raw:
        content = item.get("content") if isinstance(item.get("content"), dict) else item
        title = str(content.get("title") or item.get("title") or "").strip()
        if not title:
            continue
        label, reason = _headline_label(title)
        if label == "severe_negative":
            severe += 1
        elif label == "negative":
            negative += 1
        elif label == "positive":
            positive += 1
        provider = content.get("provider") if isinstance(content.get("provider"), dict) else {}
        click = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
        headlines.append(
            {
                "headline": title,
                "source": provider.get("displayName") or item.get("publisher") or "yfinance",
                "published_at": _published_at(content.get("pubDate") or item.get("providerPublishTime")),
                "sentiment_label": label,
                "classifier_reason": reason,
                "url": click.get("url") or item.get("link"),
            }
        )
    status = "checked" if headlines else "no_results"
    gate = "blocked_severe_negative" if severe else "passed" if headlines else "no_recent_material_news"
    return {
        "status": status,
        "provider": "yfinance",
        "latest_news_checked": True,
        "news_gate_status": gate,
        "headlines": headlines,
        "positive_count": positive,
        "negative_count": negative,
        "severe_negative_count": severe,
        "mixed_count": max(0, len(headlines) - positive - negative - severe),
    }


def _headline_label(title: str) -> tuple[str, str]:
    lower = title.lower()
    severe_words = ["fraud", "bankruptcy", "sec investigation", "criminal", "default", "delisting"]
    negative_words = ["downgrade", "lawsuit", "probe", "misses", "cuts guidance", "layoffs", "recall"]
    positive_words = ["upgrade", "beats", "raises guidance", "partnership", "contract", "launches", "record"]
    if any(word in lower for word in severe_words):
        return "severe_negative", "headline contains severe negative risk keyword"
    if any(word in lower for word in negative_words):
        return "negative", "headline contains negative risk keyword"
    if any(word in lower for word in positive_words):
        return "positive", "headline contains positive catalyst keyword"
    return "mixed", "keyword classifier found no severe signal"


def _published_at(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def _fast_value(fast: Any, key: str) -> Any:
    try:
        if isinstance(fast, dict):
            return fast.get(key)
        return getattr(fast, key)
    except Exception:
        return None


def _date_string(value: Any) -> str:
    try:
        return value.date().isoformat()
    except Exception:
        return str(value)[:10]


def _number(value: Any) -> float | None:
    try:
        if value is None:
            return None
        result = float(value)
    except (TypeError, ValueError):
        return None
    if result != result:
        return None
    return result


def _round(value: Any, digits: int = 4) -> float | None:
    number = _number(value)
    return round(number, digits) if number is not None else None


def _int(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None else None


def _pct(value: Any) -> float | None:
    number = _number(value)
    return round(number * 100, 2) if number is not None and abs(number) <= 1 else _round(number)


def _net_cash_debt(info: dict[str, Any]) -> int | None:
    cash = _int(info.get("totalCash"))
    debt = _int(info.get("totalDebt"))
    if cash is None or debt is None:
        return None
    return cash - debt


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
