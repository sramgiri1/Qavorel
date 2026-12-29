"""E*TRADE quote-first market data adapter for Qavorel.

This module intentionally exposes only quote-style market snapshots. It does
not provide news, historical OHLCV, financial statements, or order placement.
"""

from __future__ import annotations

import html
import json
import math
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.broker.etrade.etrade_auth_flow import run_auth_flow
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env, load_etrade_config
from projects.alphahunter.broker.etrade.etrade_http import ETradeHttpClient
from projects.alphahunter.broker.etrade.etrade_market_data import get_quotes
from projects.alphahunter.broker.etrade.etrade_token_store import load_token
from projects.alphahunter.nightly.providers.provider_types import ProviderField, TickerData

QUOTE_CACHE_DIR = Path("projects/alphahunter/output/cache/etrade_quotes")
PROVIDER_LOG_DIR = Path("projects/alphahunter/output/nightly/provider_logs")
LATEST_QUOTES_JSON = QUOTE_CACHE_DIR / "latest_etrade_quotes.json"
LATEST_QUOTES_HTML = QUOTE_CACHE_DIR / "latest_etrade_quotes.html"
USAGE_JSON = PROVIDER_LOG_DIR / "etrade_market_data_usage.json"
USAGE_HTML = PROVIDER_LOG_DIR / "etrade_market_data_usage.html"
ROUTING_JSON = PROVIDER_LOG_DIR / "quote_provider_routing.json"
ROUTING_HTML = PROVIDER_LOG_DIR / "quote_provider_routing.html"


PROVIDER_CAPABILITIES: dict[str, dict[str, bool]] = {
    "etrade": {
        "quotes": True,
        "batch_quotes": True,
        "bid_ask": True,
        "spread": True,
        "next_earnings_date": True,
        "option_chains": True,
        "historical_ohlcv": False,
        "news": False,
        "earnings_calendar": False,
        "financial_statements": False,
    },
    "yfinance": {
        "quotes": True,
        "batch_quotes": False,
        "bid_ask": True,
        "spread": True,
        "next_earnings_date": False,
        "option_chains": False,
        "historical_ohlcv": True,
        "news": False,
        "earnings_calendar": False,
        "financial_statements": False,
    },
    "fmp": {
        "quotes": True,
        "batch_quotes": True,
        "bid_ask": False,
        "spread": False,
        "next_earnings_date": False,
        "option_chains": False,
        "historical_ohlcv": True,
        "news": True,
        "earnings_calendar": True,
        "financial_statements": True,
    },
    "local_cache": {
        "quotes": True,
        "batch_quotes": False,
        "bid_ask": False,
        "spread": False,
        "next_earnings_date": False,
        "option_chains": False,
        "historical_ohlcv": True,
        "news": True,
        "earnings_calendar": False,
        "financial_statements": False,
    },
}


@dataclass
class EtradeQuoteSnapshot:
    ticker: str
    company_name: str | None = None
    source: str = "etrade"
    environment: str = "production"
    quote_timestamp: str | None = None
    fetched_at: str = ""
    is_realtime: bool = False
    is_delayed: bool = False
    realtime_status: str = "unknown"
    last_price: float | None = None
    bid: float | None = None
    ask: float | None = None
    bid_size: float | None = None
    ask_size: float | None = None
    spread: float | None = None
    spread_bps: float | None = None
    previous_close: float | None = None
    open: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    change: float | None = None
    percent_change: float | None = None
    volume: float | None = None
    average_volume: float | None = None
    dollar_volume: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    eps: float | None = None
    pe_ratio: float | None = None
    market_cap: float | None = None
    dividend: float | None = None
    beta: float | None = None
    next_earning_date: str | None = None
    detail_flag_used: str = "ALL"
    raw_provider_status: str | None = None
    quote_freshness_status: str = "fresh"
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class QavorelQuoteSnapshot(EtradeQuoteSnapshot):
    """Provider-neutral quote snapshot shape used by Qavorel callers."""


class ETradeMarketDataProvider:
    provider_name = "etrade"

    def __init__(self, config: dict[str, Any] | None = None, *, client: Any | None = None) -> None:
        self.config = resolve_etrade_market_data_config(config or {})
        self.client = client
        self.usage: dict[str, Any] = _empty_usage(self.config)

    @property
    def is_available(self) -> bool:
        preflight = self.preflight()
        return preflight["available"]

    def preflight(self, *, renew_if_stale: bool = False) -> dict[str, Any]:
        env = str(self.config.get("environment") or "production")
        try:
            etrade_config = load_etrade_config()
        except Exception as exc:
            return {
                "available": False,
                "environment": env,
                "credentials_present": False,
                "token_present": False,
                "warnings": [],
                "errors": [f"E*TRADE broker config unavailable: {type(exc).__name__}"],
            }
        etrade_config["environment"] = env
        creds = credentials_from_env(env)
        token = load_token(config=etrade_config)
        warnings: list[str] = []
        errors: list[str] = []
        if not creds.get("consumer_key") or not creds.get("consumer_secret"):
            errors.append("E*TRADE consumer key/secret missing.")
        if token is None:
            errors.append("E*TRADE OAuth token missing.")
        elif token.environment != env:
            errors.append(f"E*TRADE token environment is {token.environment}; requested {env}.")
        elif getattr(token, "token_type", "access_token") != "access_token":
            errors.append("E*TRADE OAuth token is a request token; verifier exchange is required.")
        elif _token_likely_stale(token.issued_at):
            warnings.append("E*TRADE OAuth token may be inactive/stale.")
            if renew_if_stale and bool(self.config.get("auto_renew_token", True)):
                try:
                    result = run_auth_flow(etrade_config, renew=True)
                    self.usage["token_renew_attempted"] = True
                    self.usage["token_renew_result"] = result.get("status")
                    token = load_token(config=etrade_config)
                    if token is None or token.environment != env:
                        errors.append("E*TRADE OAuth token renew did not produce a usable token.")
                except Exception as exc:  # pragma: no cover - exercised by integration smoke.
                    self.usage["token_renew_attempted"] = True
                    self.usage["token_renew_result"] = f"failed:{type(exc).__name__}"
                    errors.append(f"E*TRADE OAuth token renew failed: {type(exc).__name__}")
        return {
            "available": not errors,
            "environment": env,
            "credentials_present": bool(creds.get("consumer_key") and creds.get("consumer_secret")),
            "token_present": token is not None,
            "warnings": warnings,
            "errors": errors,
        }

    def fetch_quotes(
        self,
        symbols: list[str],
        *,
        provider_mode: str = "live",
        detail_flag: str | None = None,
        require_earnings_date: bool | None = None,
        batch_size: int | None = None,
        max_calls: int | None = None,
    ) -> dict[str, Any]:
        symbols = _dedupe_symbols(symbols)
        fetched_at = _utc_now()
        detail = str(detail_flag or self.config.get("default_detail_flag") or "ALL").upper()
        require_earnings = bool(self.config.get("require_earnings_date", True) if require_earnings_date is None else require_earnings_date)
        batch = max(1, int(batch_size or self.config.get("batch_size") or 25))
        max_allowed = max(0, int(max_calls if max_calls is not None else self.config.get("max_quote_calls_per_run") or 40))
        if not bool(self.config.get("allow_override_symbol_count", False)):
            batch = min(batch, 25)
        self.usage.update({"symbols_requested": symbols, "detail_flag": detail, "require_earnings_date": require_earnings, "batch_size": batch, "max_quote_calls_per_run": max_allowed})

        if not symbols:
            return self._finish([], status="failed", errors=["No symbols provided."], fetched_at=fetched_at)
        if str(self.config.get("environment")) == "sandbox" and bool(self.config.get("never_use_sandbox_quotes_for_live_selection", True)):
            self.usage["warnings"].append("Sandbox quote data is marked sandbox_sample and cannot be used for live selection.")
        cached = [] if provider_mode == "live" and bool(self.config.get("refresh_cache", False)) else self._load_fresh_cached(symbols, detail, require_earnings)
        by_ticker = {item.ticker: item for item in cached}
        missing = [symbol for symbol in symbols if symbol not in by_ticker]
        calls_made = 0
        live_allowed = provider_mode in {"live", "cache-first", "fmp-live", "yfinance-only"} and max_allowed > 0
        if missing and live_allowed:
            preflight = self.preflight(renew_if_stale=True)
            self.usage["preflight"] = preflight
            if preflight["available"]:
                try:
                    etrade_runtime_config = {**load_etrade_config(), "environment": str(self.config.get("environment") or "production")}
                except Exception:
                    etrade_runtime_config = {"environment": str(self.config.get("environment") or "production")}
                client = self.client or ETradeHttpClient(etrade_runtime_config, token=load_token(config=etrade_runtime_config))
                for chunk in _chunks(missing, batch):
                    if calls_made >= max_allowed:
                        self.usage["warnings"].append("E*TRADE quote call budget exhausted.")
                        break
                    try:
                        raw = get_quotes(client, chunk, detail_flag=detail, require_earnings_date=require_earnings)
                        calls_made += 1
                        snapshots = normalize_etrade_quote_payload(
                            raw,
                            environment=str(self.config.get("environment") or "production"),
                            detail_flag=detail,
                            fetched_at=_utc_now(),
                        )
                        for snapshot in snapshots:
                            by_ticker[snapshot.ticker] = snapshot
                            _write_snapshot_cache(snapshot, detail, require_earnings)
                    except Exception as exc:
                        calls_made += 1
                        self.usage["errors"].append(f"E*TRADE quote batch failed for {','.join(chunk)}: {type(exc).__name__}: {_sanitize(str(exc))}")
                    throttle = float(self.config.get("throttle_seconds_between_batches") or 0)
                    if throttle:
                        time.sleep(throttle)
            else:
                self.usage["errors"].extend(preflight["errors"])
        elif missing:
            self.usage["warnings"].append(f"E*TRADE live quotes skipped in provider_mode={provider_mode}.")

        snapshots = [by_ticker[symbol] for symbol in symbols if symbol in by_ticker]
        self.usage["etrade_quote_calls_attempted"] = calls_made
        self.usage["etrade_quote_calls_succeeded"] = calls_made if not self.usage["errors"] else max(0, calls_made - len(self.usage["errors"]))
        self.usage["symbols_returned"] = [item.ticker for item in snapshots]
        self.usage["symbols_missing"] = [symbol for symbol in symbols if symbol not in by_ticker]
        self.usage["realtime_count"] = sum(1 for item in snapshots if item.realtime_status == "realtime")
        self.usage["delayed_count"] = sum(1 for item in snapshots if item.realtime_status == "delayed")
        self.usage["unknown_count"] = sum(1 for item in snapshots if item.realtime_status == "unknown")
        self.usage["sandbox_sample_count"] = sum(1 for item in snapshots if item.realtime_status == "sandbox_sample")
        self.usage["fmp_calls_avoided_estimate"] = len(snapshots)
        return self._finish(snapshots, status="succeeded" if snapshots else "failed", fetched_at=fetched_at)

    def _load_fresh_cached(self, symbols: list[str], detail: str, require_earnings: bool) -> list[EtradeQuoteSnapshot]:
        output: list[EtradeQuoteSnapshot] = []
        now = time.time()
        for symbol in symbols:
            path = _snapshot_cache_path(symbol, detail, require_earnings)
            if not path.exists():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                snapshot = EtradeQuoteSnapshot(**{key: value for key, value in payload.items() if key in EtradeQuoteSnapshot.__dataclass_fields__})
            except Exception:
                continue
            age = now - path.stat().st_mtime
            ttl = _cache_ttl_seconds(snapshot, self.config)
            if age <= ttl and snapshot.realtime_status != "sandbox_sample":
                snapshot.quote_freshness_status = "fresh"
                output.append(snapshot)
        return output

    def _finish(self, snapshots: list[EtradeQuoteSnapshot], *, status: str, fetched_at: str | None = None, errors: list[str] | None = None) -> dict[str, Any]:
        if errors:
            self.usage["errors"].extend(errors)
        payload = {
            **brand_metadata(),
            "generated_at": fetched_at or _utc_now(),
            "status": status,
            "provider": "etrade",
            "environment": self.config.get("environment"),
            "snapshots": [item.to_dict() for item in snapshots],
            "usage": self.usage,
            "warnings": self.usage.get("warnings", []),
            "errors": self.usage.get("errors", []),
        }
        write_quote_outputs(payload)
        write_provider_usage(self.usage)
        write_quote_provider_routing(self.config)
        return payload

    def get_ticker_data(self, ticker: str, *, provider_mode: str = "live") -> TickerData | None:
        payload = self.fetch_quotes([ticker], provider_mode=provider_mode)
        snapshots = payload.get("snapshots") or []
        if not snapshots:
            return None
        return snapshot_to_ticker_data(EtradeQuoteSnapshot(**snapshots[0]))


def resolve_etrade_market_data_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    source = dict(config or {})
    nested = source.get("etrade_market_data") if isinstance(source.get("etrade_market_data"), dict) else {}
    if nested:
        source = {**source, **nested}
    return {
        "enabled": bool(source.get("enabled", True)),
        "use_as_primary_quote_provider": bool(source.get("use_as_primary_quote_provider", True)),
        "environment": str(source.get("environment") or source.get("quote_environment") or "production"),
        "default_detail_flag": str(source.get("default_detail_flag") or "ALL").upper(),
        "require_earnings_date": bool(source.get("require_earnings_date", True)),
        "batch_size": int(source.get("batch_size") or 25),
        "allow_override_symbol_count": bool(source.get("allow_override_symbol_count", False)),
        "max_quote_calls_per_run": int(source.get("max_quote_calls_per_run") or 40),
        "throttle_seconds_between_batches": float(source.get("throttle_seconds_between_batches") or 0.25),
        "require_realtime_for_sandbox_eligibility": bool(source.get("require_realtime_for_sandbox_eligibility", True)),
        "allow_delayed_for_analysis": bool(source.get("allow_delayed_for_analysis", True)),
        "never_use_sandbox_quotes_for_live_selection": bool(source.get("never_use_sandbox_quotes_for_live_selection", True)),
        "realtime_cache_ttl_seconds": int(source.get("realtime_cache_ttl_seconds") or 60),
        "delayed_cache_ttl_seconds": int(source.get("delayed_cache_ttl_seconds") or 900),
        "auto_renew_token": bool(source.get("auto_renew_token", True)),
        "refresh_cache": bool(source.get("refresh_cache", False)),
    }


def normalize_etrade_quote_payload(raw: Any, *, environment: str, detail_flag: str, fetched_at: str | None = None) -> list[EtradeQuoteSnapshot]:
    fetched = fetched_at or _utc_now()
    rows = _extract_quote_rows(raw)
    snapshots: list[EtradeQuoteSnapshot] = []
    for row in rows:
        merged = _flatten_quote_row(row)
        ticker = _text(merged.get("symbol") or merged.get("ticker") or merged.get("product_symbol"))
        if not ticker:
            continue
        last = _num(_first(merged, "lastTrade", "lastPrice", "last", "price", "currentPrice", "close", "lastTradePrice"))
        bid = _num(_first(merged, "bid", "bidPrice"))
        ask = _num(_first(merged, "ask", "askPrice"))
        previous = _num(_first(merged, "previousClose", "prevClose", "priorClose"))
        change = _num(_first(merged, "changeClose", "change", "netChange"))
        pct = _num(_first(merged, "changeClosePercentage", "percentChange", "changePercent"))
        if pct is None and last is not None and previous:
            pct = (last - previous) / previous * 100
        spread = ask - bid if bid is not None and ask is not None else None
        spread_bps = (spread / last * 10_000) if spread is not None and last else None
        volume = _num(_first(merged, "totalVolume", "volume", "lastVolume"))
        avg_volume = _num(_first(merged, "averageVolume", "avgVolume", "tenDayAverageVolume"))
        status = _realtime_status(merged, environment)
        snapshots.append(
            EtradeQuoteSnapshot(
                ticker=ticker.upper(),
                company_name=_text(_first(merged, "companyName", "company", "description", "securityName")),
                environment=environment,
                quote_timestamp=_text(_first(merged, "dateTimeUTC", "dateTime", "quoteTime", "timeOfLastTrade")),
                fetched_at=fetched,
                is_realtime=status == "realtime",
                is_delayed=status == "delayed",
                realtime_status=status,
                last_price=last,
                bid=bid,
                ask=ask,
                bid_size=_num(_first(merged, "bidSize")),
                ask_size=_num(_first(merged, "askSize")),
                spread=_round(spread),
                spread_bps=_round(spread_bps),
                previous_close=previous,
                open=_num(_first(merged, "open", "openPrice")),
                day_high=_num(_first(merged, "high", "dayHigh")),
                day_low=_num(_first(merged, "low", "dayLow")),
                change=change,
                percent_change=_round(pct),
                volume=volume,
                average_volume=avg_volume,
                dollar_volume=_round(last * volume) if last and volume else None,
                week_52_high=_num(_first(merged, "week52High", "high52", "yearHigh")),
                week_52_low=_num(_first(merged, "week52Low", "low52", "yearLow")),
                eps=_num(_first(merged, "eps", "epsTTM")),
                pe_ratio=_num(_first(merged, "pe", "peRatio")),
                market_cap=_num(_first(merged, "marketCap", "marketCapitalization")),
                dividend=_num(_first(merged, "dividend", "annualDividend")),
                beta=_num(_first(merged, "beta")),
                next_earning_date=_text(_first(merged, "nextEarningDate", "nextEarningsDate")),
                detail_flag_used=detail_flag,
                raw_provider_status=_text(_first(merged, "quoteStatus", "status")),
                quote_freshness_status="sandbox_sample" if status == "sandbox_sample" else "fresh",
                warnings=[] if status != "sandbox_sample" else ["sandbox quote sample; not valid for live selection"],
            )
        )
    return snapshots


def snapshot_to_ticker_data(snapshot: EtradeQuoteSnapshot) -> TickerData:
    data = TickerData(
        ticker=snapshot.ticker,
        company_name=snapshot.company_name or snapshot.ticker,
        latest_price=snapshot.last_price,
        latest_price_time=snapshot.quote_timestamp or snapshot.fetched_at,
        market_cap=snapshot.market_cap,
        average_volume=snapshot.average_volume,
        average_dollar_volume_30d=snapshot.dollar_volume,
        earnings_date=snapshot.next_earning_date,
        upcoming_earnings_date=snapshot.next_earning_date,
        primary_provider="etrade",
        price_history=[],
        warnings=list(snapshot.warnings),
        errors=list(snapshot.errors),
    )
    source_fields = {
        "latest_price": snapshot.last_price,
        "latest_price_time": snapshot.quote_timestamp or snapshot.fetched_at,
        "market_cap": snapshot.market_cap,
        "average_volume": snapshot.average_volume,
        "average_dollar_volume_30d": snapshot.dollar_volume,
        "earnings_date": snapshot.next_earning_date,
        "upcoming_earnings_date": snapshot.next_earning_date,
    }
    data.provider_sources = {
        field: ProviderField(value=value, provider="etrade", fetched_at=snapshot.fetched_at, confidence=0.9, notes=[f"quote_status:{snapshot.realtime_status}"], source_endpoint="etrade_quote").to_dict()
        for field, value in source_fields.items()
        if value not in (None, "", [], {})
    }
    data.field_sources = dict(data.provider_sources)
    data.data_quality["quote_provider"] = "etrade"
    data.data_quality["quote_realtime_status"] = snapshot.realtime_status
    data.data_quality["quote_freshness_status"] = snapshot.quote_freshness_status
    return data


def quote_snapshot_rows_for_yahoo_style(snapshots: list[EtradeQuoteSnapshot]) -> list[dict[str, Any]]:
    rows = []
    for item in snapshots:
        rows.append(
            {
                "symbol": item.ticker,
                "shortName": item.company_name or item.ticker,
                "regularMarketPrice": item.last_price,
                "regularMarketPreviousClose": item.previous_close,
                "regularMarketChange": item.change,
                "regularMarketChangePercent": item.percent_change,
                "regularMarketVolume": item.volume,
                "averageVolume": item.average_volume,
                "regularMarketDayHigh": item.day_high,
                "regularMarketDayLow": item.day_low,
                "regularMarketOpen": item.open,
                "provider_timestamp": item.fetched_at,
                "provider_source": "etrade_computed_quotes",
                "quote_provider": "etrade",
                "realtime_status": item.realtime_status,
                "spread_bps": item.spread_bps,
            }
        )
    return rows


def write_quote_outputs(payload: dict[str, Any]) -> dict[str, str]:
    QUOTE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe_payload(payload)
    LATEST_QUOTES_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{_money(item.get('last_price'))}</td>"
        f"<td>{html.escape(str(item.get('bid') or ''))}</td>"
        f"<td>{html.escape(str(item.get('ask') or ''))}</td>"
        f"<td>{html.escape(str(item.get('spread_bps') or ''))}</td>"
        f"<td>{html.escape(str(item.get('percent_change') or ''))}</td>"
        f"<td>{html.escape(str(item.get('volume') or ''))}</td>"
        f"<td>{html.escape(str(item.get('realtime_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('fetched_at') or ''))}</td>"
        "</tr>"
        for item in safe.get("snapshots", [])
    )
    rows = rows or "<tr><td colspan='9'>No E*TRADE quote snapshots.</td></tr>"
    LATEST_QUOTES_HTML.write_text(_html_page("E*TRADE Quote Cache", f"<table><thead><tr><th>Ticker</th><th>Last</th><th>Bid</th><th>Ask</th><th>Spread bps</th><th>% Chg</th><th>Volume</th><th>Status</th><th>Fetched</th></tr></thead><tbody>{rows}</tbody></table>"), encoding="utf-8")
    return {"latest_etrade_quotes_json": str(LATEST_QUOTES_JSON), "latest_etrade_quotes_html": str(LATEST_QUOTES_HTML)}


def write_provider_usage(usage: dict[str, Any]) -> dict[str, str]:
    PROVIDER_LOG_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe_payload({**brand_metadata(), "generated_at": _utc_now(), **usage})
    USAGE_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else str(v))}</td></tr>" for k, v in safe.items())
    USAGE_HTML.write_text(_html_page("E*TRADE Market Data Usage", f"<table>{rows}</table>"), encoding="utf-8")
    return {"etrade_market_data_usage_json": str(USAGE_JSON), "etrade_market_data_usage_html": str(USAGE_HTML)}


def write_quote_provider_routing(config: dict[str, Any] | None = None) -> dict[str, str]:
    PROVIDER_LOG_DIR.mkdir(parents=True, exist_ok=True)
    cfg = resolve_etrade_market_data_config(config or {})
    payload = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "quote_provider_order": ["etrade", "yfinance", "fmp", "local_cache"] if cfg.get("enabled") else ["yfinance", "fmp", "local_cache"],
        "historical_ohlcv_order": ["local_cache", "yfinance", "fmp"],
        "news_provider_order": ["fmp", "finnhub", "local_cache"],
        "earnings_calendar_order": ["nasdaq", "fmp"],
        "provider_capabilities": PROVIDER_CAPABILITIES,
        "etrade_market_data": cfg,
    }
    safe = _safe_payload(payload)
    ROUTING_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else str(v))}</td></tr>" for k, v in safe.items())
    ROUTING_HTML.write_text(_html_page("Quote Provider Routing", f"<table>{rows}</table>"), encoding="utf-8")
    return {"quote_provider_routing_json": str(ROUTING_JSON), "quote_provider_routing_html": str(ROUTING_HTML)}


def _extract_quote_rows(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        for path in (
            ("QuoteResponse", "QuoteData"),
            ("quoteResponse", "quoteData"),
            ("QuoteData",),
            ("quotes",),
            ("data",),
        ):
            value: Any = raw
            for key in path:
                value = value.get(key) if isinstance(value, dict) else None
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                return [value]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _flatten_quote_row(row: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}

    def visit(prefix: str, obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                flat_key = str(key)
                if flat_key not in merged and not isinstance(value, (dict, list)):
                    merged[flat_key] = value
                if prefix:
                    merged.setdefault(f"{prefix}_{flat_key}", value if not isinstance(value, (dict, list)) else None)
                visit(flat_key, value)
        elif isinstance(obj, list):
            for item in obj:
                visit(prefix, item)

    visit("", row)
    product = row.get("Product") or row.get("product") or {}
    if isinstance(product, dict):
        if product.get("symbol"):
            merged["product_symbol"] = product.get("symbol")
        if product.get("securityType"):
            merged["securityType"] = product.get("securityType")
    return merged


def _first(row: dict[str, Any], *keys: str) -> Any:
    lowered = {str(k).lower(): v for k, v in row.items()}
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
        value = lowered.get(key.lower())
        if value not in (None, ""):
            return value
    return None


def _realtime_status(row: dict[str, Any], environment: str) -> str:
    if environment == "sandbox":
        return "sandbox_sample"
    raw = str(_first(row, "quoteStatus", "status", "realtimeStatus") or "").lower()
    text = " ".join(str(value).lower() for value in row.values() if isinstance(value, str))
    combined = f"{raw} {text}"
    if "real" in combined:
        return "realtime"
    if "delay" in combined:
        return "delayed"
    return "unknown"


def _snapshot_cache_path(ticker: str, detail: str, require_earnings: bool) -> Path:
    safe = "".join(ch for ch in ticker.upper() if ch.isalnum() or ch in {"-", "."})
    return QUOTE_CACHE_DIR / f"{safe}_{detail}_{'earnings' if require_earnings else 'noearnings'}.json"


def _write_snapshot_cache(snapshot: EtradeQuoteSnapshot, detail: str, require_earnings: bool) -> None:
    QUOTE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _snapshot_cache_path(snapshot.ticker, detail, require_earnings).write_text(json.dumps(snapshot.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _cache_ttl_seconds(snapshot: EtradeQuoteSnapshot, config: dict[str, Any]) -> int:
    if snapshot.realtime_status == "sandbox_sample":
        return 0
    if snapshot.realtime_status == "delayed":
        return int(config.get("delayed_cache_ttl_seconds") or 900)
    return int(config.get("realtime_cache_ttl_seconds") or 60)


def _empty_usage(config: dict[str, Any]) -> dict[str, Any]:
    return {
        "generated_at": _utc_now(),
        "provider": "etrade",
        "environment": config.get("environment"),
        "etrade_quote_calls_attempted": 0,
        "etrade_quote_calls_succeeded": 0,
        "etrade_quote_calls_failed": 0,
        "symbols_requested": [],
        "symbols_returned": [],
        "symbols_missing": [],
        "fallback_provider_used": None,
        "fmp_calls_avoided_estimate": 0,
        "realtime_count": 0,
        "delayed_count": 0,
        "unknown_count": 0,
        "sandbox_sample_count": 0,
        "token_renew_attempted": False,
        "token_renew_result": None,
        "warnings": [],
        "errors": [],
    }


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _dedupe_symbols(values: list[str]) -> list[str]:
    output: list[str] = []
    for value in values:
        for part in str(value or "").replace(";", ",").split(","):
            symbol = part.strip().upper()
            if symbol and symbol not in output:
                output.append(symbol)
    return output


def _token_likely_stale(issued_at: str | None) -> bool:
    if not issued_at:
        return False
    try:
        text = str(issued_at).replace("Z", "+00:00")
        issued = datetime.fromisoformat(text)
        if issued.tzinfo is None:
            issued = issued.replace(tzinfo=timezone.utc)
    except Exception:
        return False
    age_minutes = (datetime.now(timezone.utc) - issued.astimezone(timezone.utc)).total_seconds() / 60
    return age_minutes >= 110


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(str(value).replace(",", "").replace("$", "").replace("%", ""))
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _round(value: float | None) -> float | None:
    return round(float(value), 4) if value is not None else None


def _money(value: Any) -> str:
    number = _num(value)
    return f"${number:.2f}" if number is not None else ""


def _sanitize(text: str) -> str:
    return str(text).replace("oauth_token=", "oauth_token=[REDACTED]").replace("oauth_token_secret=", "oauth_token_secret=[REDACTED]").replace("token=", "token=[REDACTED]")


def _safe_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _safe_payload(item) for key, item in value.items() if not str(key).startswith("_")}
    if isinstance(value, list):
        return [_safe_payload(item) for item in value]
    if isinstance(value, str):
        return _sanitize(value)
    return value


def _html_page(title: str, body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.meta{color:#64748b}</style>"
        "</head><body>"
        f"<h1>{html.escape(PRODUCT_BRAND)} {html.escape(title)}</h1>"
        f"{body}</body></html>"
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
