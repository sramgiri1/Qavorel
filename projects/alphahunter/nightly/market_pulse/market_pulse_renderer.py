"""HTML rendering for market-pulse artifacts."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any


def render_market_pulse_html(payload: dict[str, Any], path: str | Path) -> None:
    rows = "".join(_quote_row(row) for row in payload.get("index_snapshot", []))
    movers = "".join(_mover_row(row) for row in payload.get("market_movers", []))
    losers = "".join(_mover_row(row) for row in payload.get("market_losers", []))
    news = "".join(_news_row(row) for row in payload.get("market_news", []))
    sp500_news = "".join(_news_row(row) for row in payload.get("sp500_news", []))
    sector_news = "".join(_sector_news_row(row) for row in payload.get("sector_news", []))
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    errors = "".join(f"<li>{html.escape(str(e))}</li>" for e in payload.get("errors", []))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Qavorel Market Pulse</title>"
        "<style>body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;margin:28px;color:#18213a;background:#f6f8fb}"
        "section{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:18px;margin:16px 0}table{border-collapse:collapse;width:100%}"
        "th,td{padding:8px 10px;border-bottom:1px solid #edf0f5;text-align:left}th{font-size:11px;text-transform:uppercase;color:#6b7280}.pos{color:#16813a}.neg{color:#b42356}.muted{color:#6b7280}</style>"
        "</head><body>"
        f"<h1>Qavorel Market Pulse</h1><p class='muted'>Generated {html.escape(str(payload.get('generated_at') or ''))}. Provider mode: {html.escape(str(payload.get('provider_mode') or 'unknown'))}.</p>"
        f"<section><h2>SPY Live</h2>{_quote_summary(payload.get('spy_live', {}))}</section>"
        f"<section><h2>Index Snapshot</h2><table><thead><tr><th>Symbol</th><th>Price</th><th>Change %</th><th>Provider</th><th>Freshness</th></tr></thead><tbody>{rows}</tbody></table></section>"
        f"<section><h2>Top 5 Market Movers</h2><table><thead><tr><th>Rank</th><th>Ticker</th><th>Price</th><th>Change %</th><th>Reason</th><th>Freshness</th></tr></thead><tbody>{movers}</tbody></table></section>"
        f"<section><h2>Top 5 Market Losers</h2><table><thead><tr><th>Rank</th><th>Ticker</th><th>Price</th><th>Change %</th><th>Reason</th><th>Freshness</th></tr></thead><tbody>{losers}</tbody></table></section>"
        f"<section><h2>Market News</h2><ul>{news or '<li>Market news unavailable.</li>'}</ul></section>"
        f"<section><h2>S&amp;P 500 News</h2><ul>{sp500_news or '<li>S&amp;P 500 news unavailable.</li>'}</ul></section>"
        f"<section><h2>Sector News</h2><ul>{sector_news or '<li>Sector news unavailable.</li>'}</ul></section>"
        f"<section><h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul><h2>Errors</h2><ul>{errors or '<li>None</li>'}</ul></section>"
        "</body></html>",
        encoding="utf-8",
    )


def render_market_pulse_quality(payload: dict[str, Any], path: str | Path) -> dict[str, Any]:
    checks = [
        _check("spy_live_present", bool(payload.get("spy_live", {}).get("symbol"))),
        _check("spy_freshness_present", bool(payload.get("spy_live", {}).get("freshness_status"))),
        _check("index_snapshot_present", len(payload.get("index_snapshot", [])) >= 1),
        _check("movers_present", len(payload.get("market_movers", [])) >= 1),
        _check("losers_present", len(payload.get("market_losers", [])) >= 1),
        _check("market_news_has_status", all(item.get("freshness_status") for item in payload.get("market_news", []))),
        _check("sp500_news_has_status", all(item.get("freshness_status") for item in payload.get("sp500_news", []))),
        _check("sector_news_has_status", all(item.get("freshness_status") for item in payload.get("sector_news", []))),
    ]
    failures = [item for item in checks if item["status"] == "failed"]
    quality = {"status": "passed" if not failures else "failed", "checks": checks, "failures": failures, "warnings": payload.get("warnings", [])}
    rows = "".join(f"<tr><td>{html.escape(c['name'])}</td><td>{html.escape(c['status'])}</td></tr>" for c in checks)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Market Pulse Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}table{border-collapse:collapse;width:100%}</style></head><body>"
        f"<h1>Market Pulse Quality: {html.escape(quality['status'])}</h1><table><tbody>{rows}</tbody></table></body></html>",
        encoding="utf-8",
    )
    return quality


def _check(name: str, passed: bool) -> dict[str, str]:
    return {"name": name, "status": "passed" if passed else "failed"}


def _quote_summary(row: dict[str, Any]) -> str:
    return (
        f"<div><strong>{html.escape(str(row.get('symbol') or 'SPY'))}</strong> "
        f"{html.escape(_money(row.get('price')))} "
        f"<span class='{_num_class(row.get('change_pct'))}'>{html.escape(_pct(row.get('change_pct')))}</span></div>"
        f"<div class='muted'>Provider: {html.escape(str(row.get('provider') or 'unknown'))}; freshness: {html.escape(str(row.get('freshness_status') or 'missing'))}</div>"
    )


def _quote_row(row: dict[str, Any]) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(str(row.get('symbol') or '--'))}</td>"
        f"<td>{html.escape(_money(row.get('price')))}</td>"
        f"<td class='{_num_class(row.get('change_pct'))}'>{html.escape(_pct(row.get('change_pct')))}</td>"
        f"<td>{html.escape(str(row.get('provider') or 'unknown'))}</td>"
        f"<td>{html.escape(str(row.get('freshness_status') or 'missing'))}</td>"
        "</tr>"
    )


def _mover_row(row: dict[str, Any]) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(str(row.get('rank') or '--'))}</td>"
        f"<td>{html.escape(str(row.get('ticker') or row.get('symbol') or '--'))}</td>"
        f"<td>{html.escape(_money(row.get('price')))}</td>"
        f"<td class='{_num_class(row.get('change_pct'))}'>{html.escape(_pct(row.get('change_pct')))}</td>"
        f"<td>{html.escape(str(row.get('catalyst_summary') or 'Reason unavailable - news refresh needed.'))}</td>"
        f"<td>{html.escape(str(row.get('freshness_status') or 'missing'))}</td>"
        "</tr>"
    )


def _news_row(row: dict[str, Any]) -> str:
    return f"<li><strong>{html.escape(str(row.get('headline') or 'News unavailable'))}</strong> <span class='muted'>{html.escape(str(row.get('source') or row.get('provider') or 'unknown'))} · {html.escape(str(row.get('freshness_status') or 'missing'))}</span></li>"


def _sector_news_row(row: dict[str, Any]) -> str:
    return f"<li><strong>{html.escape(str(row.get('sector') or 'Sector'))}</strong>: {html.escape(str(row.get('headline') or 'News unavailable'))} <span class='muted'>{html.escape(str(row.get('freshness_status') or 'missing'))}</span></li>"


def _money(value: Any) -> str:
    return f"${float(value):,.2f}" if isinstance(value, (int, float)) else "--"


def _pct(value: Any) -> str:
    return f"{float(value):+.2f}%" if isinstance(value, (int, float)) else "--"


def _num_class(value: Any) -> str:
    return "pos" if isinstance(value, (int, float)) and value >= 0 else "neg" if isinstance(value, (int, float)) else ""
