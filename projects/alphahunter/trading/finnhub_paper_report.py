"""Performance report for local Finnhub paper trading."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import brand_metadata
from projects.alphahunter.trading.finnhub_paper_config import load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_paper_ledger import closed_trades, load_meta, open_positions
from projects.alphahunter.trading.finnhub_quote_client import fetch_finnhub_quote, fetch_finnhub_quotes

OUT = Path("projects/alphahunter/output/trading/finnhub_paper")
QuoteFetcher = Callable[[list[str]], dict[str, dict[str, Any]]]


def write_performance_report(
    *,
    quote_fetcher: QuoteFetcher | None = None,
    now: datetime | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    paper = load_finnhub_paper_config(config or {})
    opens = open_positions(fail_closed=True)
    closed = closed_trades(fail_closed=True)
    symbols = [str(pos.get("ticker") or "").upper() for pos in opens]
    max_age = float(paper.get("max_quote_age_seconds") or 60)
    if quote_fetcher:
        quotes = quote_fetcher(symbols + ["SPY"]) if symbols or True else {}
        spy_quote = quotes.get("SPY") or {}
    else:
        quotes = fetch_finnhub_quotes(symbols, now=now, max_age_seconds=max_age) if symbols else {}
        spy_quote = fetch_finnhub_quote("SPY", now=now, max_age_seconds=max_age)
    marked_open = []
    unrealized = 0.0
    market_value = 0.0
    cost_basis_open = 0.0
    winners = 0
    losers = 0
    for pos in opens:
        ticker = str(pos.get("ticker") or "").upper()
        quote = quotes.get(ticker) or {}
        last = quote.get("last_price") if quote.get("ok") else None
        qty = int(pos.get("net_quantity") or 0)
        entry = float(pos.get("average_buy_price") or 0)
        cost = qty * entry
        cost_basis_open += cost
        pnl = None
        value = None
        if last not in {None, ""}:
            value = qty * float(last)
            pnl = value - cost
            unrealized += pnl
            market_value += value
            if pnl > 0:
                winners += 1
            elif pnl < 0:
                losers += 1
        marked_open.append(
            {
                "ticker": ticker,
                "quantity": qty,
                "entry_price": entry,
                "last_price": last,
                "current_value": None if value is None else round(value, 4),
                "unrealized_pnl": None if pnl is None else round(pnl, 4),
                "return_pct": None if pnl is None or cost == 0 else round((pnl / cost) * 100, 4),
                "target_1": pos.get("target_1"),
                "target_2": pos.get("target_2"),
                "invalidation": pos.get("invalidation"),
                "quote_ok": bool(quote.get("ok")),
                "quote_blockers": list(quote.get("blockers") or []),
            }
        )
    realized = round(sum(float(item.get("realized_pnl") or 0) for item in closed), 4)
    closed_wins = sum(1 for item in closed if float(item.get("realized_pnl") or 0) > 0)
    closed_count = len(closed)
    win_rate = None if closed_count == 0 else round(closed_wins / closed_count, 4)
    total_pnl = round(realized + unrealized, 4)
    invested = cost_basis_open + sum(float(item.get("entry_price") or 0) * int(item.get("quantity") or 0) for item in closed)
    paper_return_pct = None if invested <= 0 else round((total_pnl / invested) * 100, 4)
    meta = load_meta()
    spy_start = _number(meta.get("spy_start_price"))
    spy_now = _number(spy_quote.get("last_price")) if spy_quote.get("ok") or spy_quote.get("last_price") else None
    spy_return_pct = None
    if spy_start and spy_now and spy_start > 0:
        spy_return_pct = round(((spy_now / spy_start) - 1.0) * 100, 4)
    excess = None if paper_return_pct is None or spy_return_pct is None else round(paper_return_pct - spy_return_pct, 4)
    payload = {
        **brand_metadata(),
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "environment": "finnhub_paper",
        "etrade_called": False,
        "open_positions": marked_open,
        "closed_trades": closed,
        "realized_pnl": realized,
        "unrealized_pnl": round(unrealized, 4),
        "total_pnl": total_pnl,
        "win_rate": win_rate,
        "closed_trade_count": closed_count,
        "open_position_count": len(marked_open),
        "paper_return_pct": paper_return_pct,
        "spy": {
            "start_price": spy_start,
            "last_price": spy_now,
            "return_pct": spy_return_pct,
            "quote_ok": bool(spy_quote.get("ok") or spy_now),
            "started_at": meta.get("started_at"),
        },
        "excess_return_pct_vs_spy": excess,
        "max_quote_age_seconds": max_age,
        "slippage_bps": paper.get("slippage_bps"),
        "limitations": [
            "Fills are simulated from Finnhub last price plus configurable slippage; Finnhub /quote has no bid/ask.",
            "Quotes older than the freshness window are rejected.",
            "This ledger is separate from the E*TRADE sandbox ledger.",
        ],
        "portfolio": {
            "total_cost_basis": round(cost_basis_open, 4),
            "total_current_value": round(market_value, 4),
            "total_unrealized_pnl": round(unrealized, 4),
            "total_return_pct": None if cost_basis_open <= 0 else round((unrealized / cost_basis_open) * 100, 4),
            "winners": winners,
            "losers": losers,
            "fill_assumption_note": "Finnhub paper fills are simulated from last price plus slippage.",
        },
        "positions": [
            {
                "ticker": item["ticker"],
                "quantity": item["quantity"],
                "entry_price": item["entry_price"],
                "last_price": item["last_price"],
                "current_value": item["current_value"],
                "unrealized_pnl": item["unrealized_pnl"],
                "return_pct": item["return_pct"],
            }
            for item in marked_open
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_finnhub_paper_performance.json"
    html_path = OUT / "latest_finnhub_paper_performance.html"
    snapshot_path = OUT / "latest_portfolio_performance_snapshot.json"
    safe = redact(payload)
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(safe), encoding="utf-8")
    snapshot_path.write_text(
        json.dumps(
            {
                **brand_metadata(),
                "generated_at": payload["generated_at"],
                "environment": "finnhub_paper",
                "source": "finnhub_paper",
                "portfolio": payload["portfolio"],
                "positions": payload["positions"],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    payload["output_paths"] = {
        "performance_json": str(json_path),
        "performance_html": str(html_path),
        "portfolio_snapshot": str(snapshot_path),
        "text_summary": str(html_path),
    }
    return payload


def render_text_summary(payload: dict[str, Any]) -> str:
    spy = payload.get("spy") if isinstance(payload.get("spy"), dict) else {}
    lines = [
        "Qavorel Finnhub paper performance",
        f"Open positions: {payload.get('open_position_count')}",
        f"Closed trades: {payload.get('closed_trade_count')}",
        f"Realized P&L: {payload.get('realized_pnl')}",
        f"Unrealized P&L: {payload.get('unrealized_pnl')}",
        f"Win rate: {payload.get('win_rate')}",
        f"Paper return %: {payload.get('paper_return_pct')}",
        f"SPY return %: {spy.get('return_pct')}",
        f"Excess vs SPY %: {payload.get('excess_return_pct_vs_spy')}",
    ]
    return "\n".join(lines) + "\n"


def _render_html(payload: dict[str, Any]) -> str:
    spy = payload.get("spy") if isinstance(payload.get("spy"), dict) else {}
    open_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('quantity') or ''))}</td>"
        f"<td>{html.escape(str(item.get('entry_price') or ''))}</td>"
        f"<td>{html.escape(str(item.get('last_price') or ''))}</td>"
        f"<td>{html.escape(str(item.get('unrealized_pnl') or ''))}</td>"
        "</tr>"
        for item in payload.get("open_positions") or []
    ) or "<tr><td colspan='5'>No open positions.</td></tr>"
    closed_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('quantity') or ''))}</td>"
        f"<td>{html.escape(str(item.get('entry_price') or ''))}</td>"
        f"<td>{html.escape(str(item.get('exit_price') or ''))}</td>"
        f"<td>{html.escape(str(item.get('realized_pnl') or ''))}</td>"
        f"<td>{html.escape(str(item.get('exit_reason') or ''))}</td>"
        "</tr>"
        for item in payload.get("closed_trades") or []
    ) or "<tr><td colspan='6'>No closed trades.</td></tr>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Finnhub Paper Performance</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%;margin:12px 0}"
        "td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        "<h1>Qavorel Finnhub Paper Performance</h1>"
        f"<p>Realized P/L: {html.escape(str(payload.get('realized_pnl')))} · "
        f"Unrealized P/L: {html.escape(str(payload.get('unrealized_pnl')))} · "
        f"Win rate: {html.escape(str(payload.get('win_rate')))}</p>"
        f"<p>Paper return: {html.escape(str(payload.get('paper_return_pct')))}% · "
        f"SPY return: {html.escape(str(spy.get('return_pct')))}% · "
        f"Excess vs SPY: {html.escape(str(payload.get('excess_return_pct_vs_spy')))}%</p>"
        "<h2>Open positions</h2><table><thead><tr><th>Ticker</th><th>Qty</th><th>Entry</th><th>Last</th><th>Unrealized</th></tr></thead>"
        f"<tbody>{open_rows}</tbody></table>"
        "<h2>Closed trades</h2><table><thead><tr><th>Ticker</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Realized</th><th>Reason</th></tr></thead>"
        f"<tbody>{closed_rows}</tbody></table>"
        "<p>Simulated Finnhub paper trading. No E*TRADE orders were placed.</p>"
        "</body></html>"
    )


def _number(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
