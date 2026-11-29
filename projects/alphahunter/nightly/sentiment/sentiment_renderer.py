"""HTML renderers for sentiment reports."""

from __future__ import annotations

import html
import json
from typing import Any


def render_market_sentiment_html(payload: dict[str, Any]) -> str:
    return _page("Qavorel Market Sentiment", _table(payload))


def render_sector_sentiment_html(payload: dict[str, Any]) -> str:
    rows = "".join(_table(row) for row in payload.get("sectors", []) if isinstance(row, dict))
    if not rows:
        rows = "<p>No sector snapshots were computed.</p>"
    return _page("Qavorel Sector Sentiment", rows)


def render_sentiment_gate_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("candidates", []):
        if not isinstance(item, dict):
            continue
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{html.escape(str(item.get('market_regime_label') or ''))}</td>"
            f"<td>{html.escape(str(item.get('sector_regime_label') or ''))}</td>"
            f"<td>{html.escape(str(item.get('sentiment_gate_status') or ''))}</td>"
            f"<td>{html.escape(str(item.get('sentiment_gate_reason') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='5'>No candidate gate evidence.</td></tr>"
    return _page("Qavorel Sentiment Gate", "<table><tr><th>Ticker</th><th>Market</th><th>Sector</th><th>Status</th><th>Reason</th></tr>" + rows + "</table>")


def render_sentiment_diagnostics_html(payload: dict[str, Any]) -> str:
    return _page("Qavorel Sentiment Diagnostics", "<pre>" + html.escape(json.dumps(payload, indent=2, sort_keys=True)) + "</pre>")


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;background:#f8fafc;padding:12px;border:1px solid #e5e7eb}</style>"
        f"</head><body><h1>{html.escape(title)}</h1>{body}</body></html>"
    )


def _table(payload: dict[str, Any]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in payload.items() if k not in {"warnings", "errors"})
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", []))
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("errors", []))
    return f"<table>{rows}</table><h3>Warnings</h3><ul>{warnings}</ul><h3>Errors</h3><ul>{errors}</ul>"
