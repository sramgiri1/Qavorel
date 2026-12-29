"""yfinance provider for AlphaHunter nightly M3."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .base import NightlyDataProvider
from .provider_types import ProviderField, ProviderResult, TickerData


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class YFinanceProvider(NightlyDataProvider):
    provider_name = "yfinance"

    def get_company_profile(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_quote(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_price_history(self, ticker: str, period: str = "1y") -> ProviderResult:
        return self.get_all_data(ticker, period)

    def get_fundamentals(self, ticker: str) -> ProviderResult:
        return self.get_all_data(ticker)

    def get_all_data(self, ticker: str, period: str = "1y") -> ProviderResult:
        fetched_at = utc_now()
        try:
            import yfinance as yf
            yf_ticker = yf.Ticker(ticker)
            history_df = yf_ticker.history(period=period, auto_adjust=False)
            if history_df is None or history_df.empty:
                return ProviderResult(False, self.provider_name, ticker, errors=["no price history returned"], fetched_at=fetched_at)
            try:
                info = dict(yf_ticker.info or {})
            except Exception as exc:
                info = {}
                info_warning = f"info unavailable: {type(exc).__name__}"
            else:
                info_warning = ""
            from projects.alphahunter.nightly.daily_bar_freshness import sanitize_price_history

            raw_history = [_history_row(index, row) for index, row in history_df.iterrows()]
            quote_close, quote_date, quote_adjusted = _same_session_quote(yf_ticker, raw_history)
            history = sanitize_price_history(
                raw_history,
                session_quote=quote_close,
                session_quote_date=quote_date,
                session_quote_adjusted=quote_adjusted,
            )
            latest_price = next((row.get("adjusted_close") or row.get("close") for row in reversed(history) if row.get("adjusted_close") or row.get("close")), None)
            normalized_info = _normalize_info(info)
            data = TickerData(
                ticker=ticker,
                company_name=info.get("longName") or info.get("shortName") or ticker,
                sector=normalized_info.get("sector"),
                industry=normalized_info.get("industry"),
                description=normalized_info.get("description"),
                exchange=normalized_info.get("exchange"),
                country=normalized_info.get("country"),
                currency=normalized_info.get("currency"),
                latest_price=latest_price,
                market_cap=normalized_info.get("market_cap"),
                shares_outstanding=normalized_info.get("shares_outstanding"),
                average_volume=normalized_info.get("average_volume"),
                price_history=history,
                revenue_growth=normalized_info.get("revenue_growth"),
                earnings_growth=normalized_info.get("earnings_growth"),
                gross_margin=normalized_info.get("gross_margin"),
                operating_margin=normalized_info.get("operating_margin"),
                profit_margin=normalized_info.get("profit_margin"),
                free_cash_flow=normalized_info.get("free_cash_flow"),
                free_cash_flow_ttm=normalized_info.get("free_cash_flow"),
                total_debt=normalized_info.get("total_debt"),
                total_cash=normalized_info.get("total_cash"),
                debt_to_equity=normalized_info.get("debt_to_equity"),
                return_on_equity=normalized_info.get("return_on_equity"),
                warnings=[info_warning] if info_warning else [],
                primary_provider=self.provider_name,
            )
            data.provider_sources = _sources_for(data, fetched_at)
            data.field_sources = dict(data.provider_sources)
            return ProviderResult(True, self.provider_name, ticker, data=data, warnings=data.warnings, fetched_at=fetched_at, raw_payload_available=True)
        except Exception as exc:
            return ProviderResult(False, self.provider_name, ticker, errors=[f"{type(exc).__name__}: {exc}"], fetched_at=fetched_at)


def _same_session_quote(yf_ticker: Any, history: list[dict[str, Any]]) -> tuple[float | None, str | None, float | None]:
    if not history:
        return None, None, None
    bar_date = str(history[-1].get("date") or "")[:10]
    quote = None
    quote_date = None
    try:
        fast = getattr(yf_ticker, "fast_info", None)
        quote = _number(getattr(fast, "last_price", None) if fast is not None else None)
        quote_date = _quote_session_date(fast) if quote is not None else None
    except Exception:
        quote = None
        quote_date = None
    if quote is None or quote_date != bar_date:
        try:
            intraday = yf_ticker.history(period="1d", interval="1m", auto_adjust=False)
            if intraday is not None and not intraday.empty:
                last_index = intraday.index[-1]
                quote = _number(intraday.iloc[-1].get("Close"))
                quote_date = str(getattr(last_index, "date", lambda: last_index)())[:10]
        except Exception:
            quote = None
            quote_date = None
    if quote is None or quote_date != bar_date:
        return None, None, None
    adjusted = quote
    last_complete = next((row for row in reversed(history[:-1]) if row.get("close") and row.get("adjusted_close")), None)
    if last_complete and last_complete.get("close"):
        adjusted = quote * (float(last_complete["adjusted_close"]) / float(last_complete["close"]))
    return quote, quote_date, adjusted


def _quote_session_date(source: Any) -> str | None:
    if source is None:
        return None
    for attr in ("last_trade_time", "regular_market_time", "regularMarketTime", "lastTradeTime"):
        raw = getattr(source, attr, None)
        if raw in {None, ""} and isinstance(source, dict):
            raw = source.get(attr)
        parsed = _coerce_session_date(raw)
        if parsed:
            return parsed
    getter = getattr(source, "get", None)
    if callable(getter):
        for key in ("last_trade_time", "regular_market_time", "regularMarketTime", "lastTradeTime"):
            parsed = _coerce_session_date(getter(key))
            if parsed:
                return parsed
    return None


def _coerce_session_date(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    if hasattr(value, "astimezone"):
        try:
            from zoneinfo import ZoneInfo

            stamp = value
            if getattr(stamp, "tzinfo", None) is None:
                stamp = stamp.replace(tzinfo=ZoneInfo("America/New_York"))
            return stamp.astimezone(ZoneInfo("America/New_York")).date().isoformat()
        except Exception:
            pass
    if hasattr(value, "date") and callable(value.date):
        try:
            return str(value.date())[:10]
        except Exception:
            pass
    try:
        number = float(value)
        if number > 10_000_000_000:
            number = number / 1000.0
        if number > 1_000_000_000:
            from datetime import datetime, timezone
            from zoneinfo import ZoneInfo

            return datetime.fromtimestamp(number, tz=timezone.utc).astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        pass
    text = str(value)
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return None


def _history_row(index: Any, row: Any) -> dict[str, Any]:
    close = _number(row.get("Close"))
    adjusted = _number(row.get("Adj Close"))
    return {
        "date": str(getattr(index, "date", lambda: index)()),
        "open": _number(row.get("Open")),
        "high": _number(row.get("High")),
        "low": _number(row.get("Low")),
        "close": close,
        "adjusted_close": adjusted if adjusted is not None else close,
        "volume": _number(row.get("Volume")),
    }


def _normalize_info(info: dict[str, Any]) -> dict[str, Any]:
    debt_to_equity = _number(info.get("debtToEquity"))
    return {
        "market_cap": _number(info.get("marketCap")),
        "shares_outstanding": _number(info.get("sharesOutstanding")),
        "average_volume": _number(info.get("averageVolume")),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "description": info.get("longBusinessSummary"),
        "exchange": info.get("exchange"),
        "country": info.get("country"),
        "currency": info.get("currency"),
        "revenue_growth": _number(info.get("revenueGrowth")),
        "earnings_growth": _number(info.get("earningsGrowth")),
        "gross_margin": _number(info.get("grossMargins")),
        "operating_margin": _number(info.get("operatingMargins")),
        "free_cash_flow": _number(info.get("freeCashflow")),
        "total_debt": _number(info.get("totalDebt")),
        "total_cash": _number(info.get("totalCash")),
        "debt_to_equity": debt_to_equity / 100 if debt_to_equity and debt_to_equity > 10 else debt_to_equity,
        "profit_margin": _number(info.get("profitMargins")),
        "return_on_equity": _number(info.get("returnOnEquity")),
    }


def _sources_for(data: TickerData, fetched_at: str) -> dict[str, dict[str, Any]]:
    sources = {}
    for field, value in data.to_dict().items():
        if field in {"provider_sources", "missing_fields", "stale_fields", "warnings", "errors", "confidence_adjustment", "data_quality", "primary_provider"}:
            continue
        if value not in (None, [], {}):
            sources[field] = ProviderField(value=value, provider="yfinance", fetched_at=fetched_at, confidence=0.8, notes=["yfinance fallback data"], source_endpoint="yfinance").to_dict()
    return sources


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number
