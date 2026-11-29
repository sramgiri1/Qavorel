"""Fixed-share sandbox portfolio attribution and performance reporting."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.nightly.sentiment import SentimentRuntime

from .sandbox_paper_ledger import compute_positions

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
ATTRIBUTION_JSON = OUT / "latest_portfolio_attribution.json"
ATTRIBUTION_HTML = OUT / "latest_portfolio_attribution.html"
PERFORMANCE_JSON = OUT / "latest_portfolio_performance_snapshot.json"
PERFORMANCE_HTML = OUT / "latest_portfolio_performance_snapshot.html"
SENTIMENT_JSON = OUT / "latest_portfolio_sentiment_attribution.json"
SENTIMENT_HTML = OUT / "latest_portfolio_sentiment_attribution.html"

FIXED_SHARE_NOTE = "Fixed-share sandbox sizing can create unequal notional exposure. This report measures the effect; it does not change order sizing."
FILL_NOTE = "Sandbox orders are assumed filled locally for paper-performance tracking. E*TRADE sandbox responses may be canned."


def build_portfolio_attribution(*, refresh_quotes: bool = True) -> dict[str, Any]:
    positions = [item for item in compute_positions() if int(item.get("net_quantity") or 0) > 0]
    quotes = _fetch_quotes([item["ticker"] for item in positions]) if refresh_quotes else {}
    rows: list[dict[str, Any]] = []
    total_cost = 0.0
    total_value = 0.0
    for pos in positions:
        ticker = str(pos.get("ticker") or "").upper()
        qty = int(pos.get("net_quantity") or 0)
        entry = _number(pos.get("average_buy_price") or pos.get("last_buy_price")) or 0.0
        quote = quotes.get(ticker, {})
        last = _number(quote.get("last_price")) or _number(pos.get("last_buy_price")) or entry
        cost = round(qty * entry, 2)
        value = round(qty * last, 2)
        pnl = round(value - cost, 2)
        total_cost += cost
        total_value += value
        rows.append(
            {
                "ticker": ticker,
                "quantity": qty,
                "entry_price": round(entry, 2),
                "last_price": round(last, 2),
                "cost_basis": cost,
                "current_value": value,
                "unrealized_pnl": pnl,
                "return_pct": _pct(pnl, cost),
                "portfolio_weight": 0.0,
                "contribution_to_total_pnl": pnl,
                "contribution_to_total_pnl_pct": 0.0,
                "contribution_to_portfolio_return": 0.0,
                "source_section": pos.get("source_section") or "unknown",
                "setup_type": pos.get("setup_type") or "unknown",
                "readiness_at_entry": pos.get("readiness_at_entry") or "unknown",
                "quote_source": quote.get("provider") or pos.get("quote_provider") or "local_ledger_fallback",
                "quote_freshness": quote.get("quote_freshness_status") or pos.get("quote_status") or "fallback",
                "fill_assumption": pos.get("fill_assumption") or FILL_NOTE,
                "quantity_mode": pos.get("quantity_mode") or "fixed_shares",
                "entry_timing_label": pos.get("entry_timing_label") or "Unknown",
                "entry_price_quality": pos.get("entry_price_quality") or "Unknown",
                "plan_source": pos.get("plan_source") or "unknown",
                "target_1": pos.get("target_1"),
                "target_2": pos.get("target_2"),
                "invalidation": pos.get("invalidation"),
                "reward_risk": pos.get("reward_risk"),
                "sector": pos.get("sector") or "Unknown",
            }
        )
    total_pnl = round(total_value - total_cost, 2)
    for row in rows:
        row["portfolio_weight"] = _pct(row["current_value"], total_value)
        row["contribution_to_total_pnl_pct"] = _pct(row["unrealized_pnl"], total_pnl) if total_pnl else 0.0
        row["contribution_to_portfolio_return"] = _pct(row["unrealized_pnl"], total_cost)
    sentiment = _attach_portfolio_sentiment(rows)
    rows.sort(key=lambda item: item["unrealized_pnl"], reverse=True)
    warnings = _concentration_warnings(rows)
    portfolio = {
        "total_cost_basis": round(total_cost, 2),
        "total_current_value": round(total_value, 2),
        "total_unrealized_pnl": total_pnl,
        "total_return_pct": _pct(total_pnl, total_cost),
        "winners": sum(1 for row in rows if row["unrealized_pnl"] > 0),
        "losers": sum(1 for row in rows if row["unrealized_pnl"] < 0),
        "largest_position": max(rows, key=lambda item: item["current_value"])["ticker"] if rows else None,
        "top_contributor": rows[0]["ticker"] if rows else None,
        "weakest_contributor": min(rows, key=lambda item: item["unrealized_pnl"])["ticker"] if rows else None,
        "top_sector_exposure": _top_sector(rows),
        "market_regime_label": sentiment.get("market_regime_label"),
        "percent_portfolio_in_supportive_sectors": sentiment.get("percent_portfolio_in_supportive_sectors"),
        "percent_portfolio_in_headwind_sectors": sentiment.get("percent_portfolio_in_headwind_sectors"),
        "concentration_warnings": warnings,
        "fixed_share_exposure_note": FIXED_SHARE_NOTE,
        "fill_assumption_note": FILL_NOTE,
    }
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "portfolio": portfolio,
        "positions": rows,
        "sentiment_attribution": sentiment,
        "warnings": warnings,
    }
    write_portfolio_attribution_outputs(payload)
    return payload


def write_portfolio_attribution_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    ATTRIBUTION_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ATTRIBUTION_HTML.write_text(render_portfolio_attribution_html(safe), encoding="utf-8")
    PERFORMANCE_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    PERFORMANCE_HTML.write_text(render_portfolio_attribution_html(safe), encoding="utf-8")
    SENTIMENT_JSON.write_text(json.dumps(redact(payload.get("sentiment_attribution", {})), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    SENTIMENT_HTML.write_text(render_portfolio_sentiment_html(redact(payload.get("sentiment_attribution", {}))), encoding="utf-8")
    return {
        "attribution_json": str(ATTRIBUTION_JSON),
        "attribution_html": str(ATTRIBUTION_HTML),
        "performance_json": str(PERFORMANCE_JSON),
        "performance_html": str(PERFORMANCE_HTML),
        "sentiment_json": str(SENTIMENT_JSON),
        "sentiment_html": str(SENTIMENT_HTML),
    }


def render_portfolio_attribution_html(payload: dict[str, Any]) -> str:
    portfolio = payload.get("portfolio", {})
    rows = ""
    for item in payload.get("positions", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quantity') or 0))}</td>"
            f"<td>{_money(item.get('entry_price'))}</td>"
            f"<td>{_money(item.get('last_price'))}</td>"
            f"<td>{_money(item.get('cost_basis'))}</td>"
            f"<td>{_money(item.get('current_value'))}</td>"
            f"<td>{_money(item.get('unrealized_pnl'))}</td>"
            f"<td>{_percent(item.get('return_pct'))}</td>"
            f"<td>{_percent(item.get('portfolio_weight'))}</td>"
            f"<td>{_percent(item.get('contribution_to_portfolio_return'))}</td>"
            f"<td>{html.escape(str(item.get('source_section') or ''))}</td>"
            f"<td>{html.escape(str(item.get('entry_timing_label') or ''))}</td>"
            f"<td>{html.escape(str(item.get('quote_source') or ''))}</td>"
            f"<td>{html.escape(str(item.get('market_regime_label') or 'Unknown'))}</td>"
            f"<td>{html.escape(str(item.get('sector_regime_label') or 'Unknown'))}</td>"
            f"<td>{html.escape(str(item.get('quantity_mode') or 'fixed_shares'))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='16'>No open sandbox positions.</td></tr>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", []))
    warning_block = f"<div class='warn'><ul>{warnings}</ul></div>" if warnings else ""
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Portfolio Attribution</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}.note{background:#eef2ff;border:1px solid #c7d2fe;border-radius:8px;padding:10px}.warn{background:#fffbeb;border:1px solid #f59e0b;border-radius:8px;padding:10px}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Portfolio Attribution</h1>"
        f"<p><strong>Cost basis:</strong> {_money(portfolio.get('total_cost_basis'))} &nbsp; <strong>Current value:</strong> {_money(portfolio.get('total_current_value'))} &nbsp; <strong>P/L:</strong> {_money(portfolio.get('total_unrealized_pnl'))} &nbsp; <strong>Return:</strong> {_percent(portfolio.get('total_return_pct'))}</p>"
        f"<p><strong>Winners:</strong> {html.escape(str(portfolio.get('winners') or 0))} &nbsp; <strong>Losers:</strong> {html.escape(str(portfolio.get('losers') or 0))} &nbsp; <strong>Largest position:</strong> {html.escape(str(portfolio.get('largest_position') or ''))}</p>"
        f"<p><strong>Market regime:</strong> {html.escape(str(portfolio.get('market_regime_label') or 'Unknown'))} &nbsp; <strong>Supportive sector exposure:</strong> {_percent(portfolio.get('percent_portfolio_in_supportive_sectors'))} &nbsp; <strong>Headwind sector exposure:</strong> {_percent(portfolio.get('percent_portfolio_in_headwind_sectors'))}</p>"
        f"<div class='note'>{html.escape(str(portfolio.get('fixed_share_exposure_note') or FIXED_SHARE_NOTE))}</div>"
        f"{warning_block}"
        "<table><thead><tr><th>Ticker</th><th>Qty</th><th>Entry</th><th>Last</th><th>Cost</th><th>Value</th><th>P/L</th><th>Return</th><th>Weight</th><th>Portfolio Return Contribution</th><th>Source</th><th>Entry Quality</th><th>Quote Source</th><th>Market</th><th>Sector</th><th>Qty Mode</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        f"<p class='note'>{html.escape(FILL_NOTE)}</p></body></html>"
    )


def render_portfolio_sentiment_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("positions", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('sector') or 'Unknown'))}</td>"
            f"<td>{html.escape(str(item.get('sector_etf') or 'SPY'))}</td>"
            f"<td>{html.escape(str(item.get('market_regime_label') or 'Unknown'))}</td>"
            f"<td>{html.escape(str(item.get('sector_regime_label') or 'Unknown'))}</td>"
            f"<td>{html.escape(str(item.get('sentiment_alignment') or 'Unknown'))}</td>"
            f"<td>{_percent(item.get('portfolio_weight'))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='7'>No open sandbox positions.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Portfolio Sentiment Attribution</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body><h1>Qavorel Portfolio Sentiment Attribution</h1>"
        f"<p><strong>Market:</strong> {html.escape(str(payload.get('market_regime_label') or 'Unknown'))}. "
        f"<strong>Supportive exposure:</strong> {_percent(payload.get('percent_portfolio_in_supportive_sectors'))}. "
        f"<strong>Headwind exposure:</strong> {_percent(payload.get('percent_portfolio_in_headwind_sectors'))}.</p>"
        "<table><tr><th>Ticker</th><th>Sector</th><th>ETF</th><th>Market</th><th>Sector Regime</th><th>Alignment</th><th>Weight</th></tr>"
        f"{rows}</table></body></html>"
    )


def _attach_portfolio_sentiment(rows: list[dict[str, Any]]) -> dict[str, Any]:
    runtime = SentimentRuntime(run_id=_now().replace("-", "").replace(":", ""), config={"_provider_mode": "live", "_sentiment_risk_mode": "normal"})
    market = runtime.market()
    supportive = 0.0
    headwind = 0.0
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        evidence = runtime.attach(row, execution_mode="portfolio")
        row.update(
            {
                "market_regime_label": evidence.market_regime_label,
                "market_sentiment_score": evidence.market_sentiment_score,
                "sector_name": evidence.sector_name,
                "sector_etf": evidence.sector_etf,
                "sector_regime_label": evidence.sector_regime_label,
                "sector_sentiment_score": evidence.sector_sentiment_score,
                "sentiment_alignment": _alignment(evidence.sector_regime_label),
            }
        )
        weight = float(row.get("portfolio_weight") or 0.0)
        if evidence.sector_regime_label in {"Sector Leadership", "Sector Supportive"}:
            supportive += weight
        if evidence.sector_regime_label in {"Sector Headwind", "Sector Severe Headwind"}:
            headwind += weight
        output_rows.append(dict(row))
    try:
        runtime.write_outputs(rows)
    except Exception:
        pass
    return {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "market_regime_label": market.market_regime_label,
        "market_sentiment_score": market.market_sentiment_score,
        "percent_portfolio_in_supportive_sectors": round(supportive, 2),
        "percent_portfolio_in_headwind_sectors": round(headwind, 2),
        "positions": output_rows,
        "warnings": market.warnings,
    }


def _alignment(label: str | None) -> str:
    if label in {"Sector Leadership", "Sector Supportive"}:
        return "supportive"
    if label in {"Sector Headwind", "Sector Severe Headwind"}:
        return "headwind"
    if label == "Sector Neutral":
        return "neutral"
    return "unknown"


def _fetch_quotes(symbols: list[str]) -> dict[str, dict[str, Any]]:
    clean = [str(symbol or "").upper().strip() for symbol in symbols if str(symbol or "").strip()]
    if not clean:
        return {}
    try:
        import yfinance as yf  # type: ignore
    except Exception:
        return {}
    fetched_at = _now()
    quotes: dict[str, dict[str, Any]] = {}
    for symbol in clean:
        try:
            info = yf.Ticker(symbol).fast_info
            last_price = _number(getattr(info, "last_price", None))
            if last_price is None:
                continue
            quotes[symbol] = {"last_price": last_price, "provider": "yfinance", "quote_freshness_status": "fresh", "fetched_at": fetched_at}
        except Exception:
            continue
    return quotes


def _concentration_warnings(rows: list[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    for row in rows:
        if float(row.get("portfolio_weight") or 0) > 25.0:
            warnings.append(f"{row.get('ticker')} is above 25% of sandbox portfolio value.")
    top_two = sum(float(row.get("portfolio_weight") or 0) for row in sorted(rows, key=lambda item: item.get("portfolio_weight") or 0, reverse=True)[:2])
    if top_two > 50.0:
        warnings.append("Top two positions are above 50% of sandbox portfolio value.")
    sector = _top_sector(rows)
    if sector and float(sector.get("weight_pct") or 0) > 40.0:
        warnings.append(f"{sector.get('sector')} sector exposure is above 40%.")
    return warnings


def _top_sector(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    weights: dict[str, float] = {}
    for row in rows:
        sector = str(row.get("sector") or "Unknown")
        weights[sector] = weights.get(sector, 0.0) + float(row.get("portfolio_weight") or 0)
    if not weights:
        return None
    sector, weight = max(weights.items(), key=lambda item: item[1])
    return {"sector": sector, "weight_pct": round(weight, 2)}


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def _pct(value: float, denominator: float) -> float:
    return round((float(value) / float(denominator)) * 100.0, 2) if denominator else 0.0


def _money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return ""


def _percent(value: Any) -> str:
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return ""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
