"""Refresh Home market-pulse data without running trading workflows."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .market_pulse_renderer import render_market_pulse_html, render_market_pulse_quality


OUT = Path("projects/alphahunter/output/nightly/market_pulse")
DEFAULT_INDEX_SYMBOLS = ["SPY", "QQQ", "IWM", "DIA", "^VIX"]
DEFAULT_MOVER_UNIVERSE = [
    "AAPL",
    "MSFT",
    "NVDA",
    "AMZN",
    "META",
    "GOOGL",
    "GOOG",
    "AVGO",
    "TSLA",
    "AMD",
    "NFLX",
    "CRM",
    "ORCL",
    "ADBE",
    "PANW",
    "CRWD",
    "NOW",
    "CRDO",
    "ALAB",
    "MRVL",
    "WDC",
    "MU",
    "MOD",
    "AAON",
    "GE",
    "RTX",
    "CAT",
    "DE",
    "JPM",
    "BAC",
    "V",
    "MA",
    "UNH",
    "LLY",
    "XOM",
    "CVX",
    "COST",
    "WMT",
    "HD",
    "SPY",
    "QQQ",
]
SECTOR_NEWS_SEEDS = [
    ("Information Technology", "XLK"),
    ("Communication Services", "XLC"),
    ("Consumer Discretionary", "XLY"),
    ("Health Care", "XLV"),
    ("Financials", "XLF"),
]


def refresh_market_pulse(*, provider_mode: str = "live", max_symbols: int = 80) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    generated_at = _utc_now()
    warnings: list[str] = []
    errors: list[str] = []
    quotes = _fetch_quotes(DEFAULT_INDEX_SYMBOLS + DEFAULT_MOVER_UNIVERSE[:max_symbols], warnings=warnings, errors=errors)
    index_snapshot = [_quote_payload(symbol, quotes.get(symbol), generated_at=generated_at) for symbol in DEFAULT_INDEX_SYMBOLS]
    spy_live = index_snapshot[0] if index_snapshot else _missing_quote("SPY", generated_at)
    ranked = [_mover_payload(symbol, quotes.get(symbol), generated_at=generated_at) for symbol in DEFAULT_MOVER_UNIVERSE[:max_symbols]]
    ranked = [row for row in ranked if isinstance(row.get("change_pct"), (int, float))]
    movers = sorted(ranked, key=lambda row: float(row.get("change_pct") or 0), reverse=True)[:5]
    losers = sorted(ranked, key=lambda row: float(row.get("change_pct") or 0))[:5]
    for idx, row in enumerate(movers, 1):
        row["rank"] = idx
    for idx, row in enumerate(losers, 1):
        row["rank"] = idx
    market_news = _fetch_news("SPY", limit=5, warnings=warnings)
    sp500_news = _fetch_news("^GSPC", limit=5, warnings=warnings) or market_news[:3]
    sector_news = _sector_news(warnings=warnings)
    payload = {
        "run_id": f"market-pulse-{generated_at.replace(':', '').replace('-', '')}",
        "generated_at": generated_at,
        "provider_mode": provider_mode,
        "refresh_scope": "home_default",
        "spy_live": spy_live,
        "index_snapshot": index_snapshot,
        "market_movers": movers,
        "market_losers": losers,
        "market_news": market_news,
        "sp500_news": sp500_news,
        "sector_news": sector_news,
        "provider_calls_used": len(set(DEFAULT_INDEX_SYMBOLS + DEFAULT_MOVER_UNIVERSE[:max_symbols])),
        "broker_place_called": False,
        "production_place_called": False,
        "live_orders_placed": 0,
        "warnings": warnings,
        "errors": errors,
    }
    _write_json("latest_spy_live.json", spy_live)
    _write_json("latest_index_snapshot.json", {"generated_at": generated_at, "items": index_snapshot})
    _write_json("latest_market_movers.json", {"generated_at": generated_at, "movers": movers})
    _write_json("latest_market_losers.json", {"generated_at": generated_at, "losers": losers})
    _write_json("latest_market_news.json", {"generated_at": generated_at, "news": market_news})
    _write_json("latest_sp500_news.json", {"generated_at": generated_at, "news": sp500_news})
    _write_json("latest_sector_news.json", {"generated_at": generated_at, "items": sector_news})
    _write_json("latest_market_pulse.json", payload)
    render_market_pulse_html(payload, OUT / "latest_market_pulse.html")
    quality = render_market_pulse_quality(payload, OUT / "latest_market_pulse_quality.html")
    _write_json("latest_market_pulse_quality.json", quality)
    return payload


def _fetch_quotes(symbols: list[str], *, warnings: list[str], errors: list[str]) -> dict[str, dict[str, Any]]:
    try:
        import yfinance as yf  # type: ignore
    except Exception as exc:
        errors.append(f"yfinance unavailable: {exc}")
        return {}
    quotes: dict[str, dict[str, Any]] = {}
    try:
        data = yf.download(" ".join(sorted(set(symbols))), period="5d", interval="1d", group_by="ticker", auto_adjust=False, threads=True, progress=False)
    except Exception as exc:
        errors.append(f"quote download failed: {exc}")
        return {}
    for symbol in sorted(set(symbols)):
        try:
            frame = data[symbol] if hasattr(data, "columns") and symbol in getattr(data.columns, "levels", [[]])[0] else data
            frame = frame.dropna(how="all")
            if frame.empty:
                continue
            latest = frame.iloc[-1]
            previous = frame.iloc[-2] if len(frame) > 1 else latest
            close = _float(latest.get("Close"))
            prev_close = _float(previous.get("Close"))
            if close is None or prev_close in {None, 0}:
                continue
            quotes[symbol] = {
                "symbol": symbol,
                "price": close,
                "change": close - float(prev_close),
                "change_pct": ((close - float(prev_close)) / float(prev_close)) * 100,
                "open": _float(latest.get("Open")),
                "high": _float(latest.get("High")),
                "low": _float(latest.get("Low")),
                "previous_close": prev_close,
                "volume": _float(latest.get("Volume")),
                "average_volume": _float(frame.tail(20)["Volume"].mean()) if "Volume" in frame else None,
                "quote_timestamp": str(getattr(latest, "name", "")),
                "provider": "yfinance",
                "freshness_status": "fresh",
            }
        except Exception as exc:
            warnings.append(f"{symbol} quote unavailable: {exc}")
    return quotes


def _fetch_news(symbol: str, *, limit: int, warnings: list[str]) -> list[dict[str, Any]]:
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return []
    try:
        raw = getattr(yf.Ticker(symbol), "news", []) or []
    except Exception as exc:
        warnings.append(f"{symbol} news unavailable: {exc}")
        raw = []
    items: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for item in raw[:limit]:
        content = item.get("content") if isinstance(item.get("content"), dict) else item
        title = content.get("title") or content.get("headline")
        if not title:
            continue
        published = content.get("pubDate") or content.get("providerPublishTime") or ""
        items.append(
            {
                "headline": str(title),
                "source": str(content.get("provider", {}).get("displayName") if isinstance(content.get("provider"), dict) else content.get("publisher") or "yfinance"),
                "published_at": str(published),
                "age_minutes": None,
                "url": str(content.get("canonicalUrl", {}).get("url") if isinstance(content.get("canonicalUrl"), dict) else content.get("link") or ""),
                "sentiment_label": "Mixed",
                "risk_label": "Review",
                "impacted_symbols": [symbol.replace("^GSPC", "SPY")],
                "impacted_sectors": [],
                "provider": "yfinance",
                "freshness_status": "fresh",
                "fetched_at": now.isoformat().replace("+00:00", "Z"),
            }
        )
    if not items:
        items.append(
            {
                "headline": "News unavailable - refresh or manual review required.",
                "source": "unavailable",
                "provider": "unavailable",
                "freshness_status": "missing",
                "sentiment_label": "Unavailable",
                "risk_label": "Unavailable",
                "impacted_symbols": [symbol.replace("^GSPC", "SPY")],
                "impacted_sectors": [],
                "url": "",
                "published_at": "",
            }
        )
    return items


def _sector_news(*, warnings: list[str]) -> list[dict[str, Any]]:
    rows = []
    for sector, etf in SECTOR_NEWS_SEEDS:
        news = _fetch_news(etf, limit=1, warnings=warnings)
        item = news[0] if news else {}
        rows.append(
            {
                "sector": sector,
                "sector_etf": etf,
                "sector_regime": "Unknown",
                "headline": item.get("headline") or "Sector news unavailable - refresh or manual review required.",
                "source": item.get("source") or "unavailable",
                "published_at": item.get("published_at") or "",
                "url": item.get("url") or "",
                "impacted_tickers": [etf],
                "sentiment_label": item.get("sentiment_label") or "Unavailable",
                "risk_label": item.get("risk_label") or "Unavailable",
                "provider": item.get("provider") or "unavailable",
                "freshness_status": item.get("freshness_status") or "missing",
            }
        )
    return rows


def _quote_payload(symbol: str, quote: dict[str, Any] | None, *, generated_at: str) -> dict[str, Any]:
    if not quote:
        return _missing_quote(symbol, generated_at)
    return {**quote, "ticker": symbol, "symbol": symbol, "fetched_at": generated_at, "age_seconds": 0}


def _mover_payload(symbol: str, quote: dict[str, Any] | None, *, generated_at: str) -> dict[str, Any]:
    row = _quote_payload(symbol, quote, generated_at=generated_at)
    return {
        "ticker": symbol,
        "company_name": symbol,
        "price": row.get("price"),
        "change_pct": row.get("change_pct"),
        "change_amount": row.get("change"),
        "volume": row.get("volume"),
        "dollar_volume": (row.get("volume") or 0) * (row.get("price") or 0) if isinstance(row.get("volume"), (int, float)) and isinstance(row.get("price"), (int, float)) else None,
        "catalyst_summary": "Reason unavailable - news refresh needed.",
        "news_status": "unavailable",
        "provider": row.get("provider"),
        "fetched_at": generated_at,
        "freshness_status": row.get("freshness_status"),
    }


def _missing_quote(symbol: str, generated_at: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "ticker": symbol,
        "provider": "unavailable",
        "fetched_at": generated_at,
        "freshness_status": "missing",
        "warnings": ["Quote unavailable."],
        "errors": [],
    }


def _write_json(name: str, payload: dict[str, Any]) -> None:
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _float(value: Any) -> float | None:
    try:
        if value != value:
            return None
        return float(value)
    except Exception:
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh Qavorel Home market pulse artifacts.")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--provider-mode", default="live")
    parser.add_argument("--max-symbols", type=int, default=80)
    args = parser.parse_args(argv)
    if not args.refresh:
        parser.error("Use --refresh.")
    payload = refresh_market_pulse(provider_mode=args.provider_mode, max_symbols=int(args.max_symbols or 80))
    print(json.dumps({"status": "completed" if not payload.get("errors") else "completed_with_warnings", "market_pulse_html": str(OUT / "latest_market_pulse.html"), "warnings": payload.get("warnings", []), "errors": payload.get("errors", [])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
