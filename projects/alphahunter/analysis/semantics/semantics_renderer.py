"""HTML renderers for decision semantics."""

from __future__ import annotations

import html
import json
from typing import Any


def render_semantics_html(payload: dict[str, Any]) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Decision Semantics</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}table{border-collapse:collapse;width:100%;margin:0 0 16px}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}th{width:30%;color:#374151}.warn{color:#92400e}.bad{color:#b91c1c}</style></head><body>"
        f"<h1>Qavorel Decision Semantics - {html.escape(str(payload.get('ticker') or ''))}</h1>"
        f"{_table({'Trend View': payload.get('trend_view'), 'Trade Action': payload.get('trade_action'), 'Execution Readiness': payload.get('execution_readiness'), 'Primary Timeframe': payload.get('primary_timeframe'), 'Reason': payload.get('reason_summary'), 'News Reaction State': payload.get('news_reaction_state')})}"
        f"<h2>Stop Framework</h2>{_table(payload.get('stop_framework', {}))}"
        f"<h2>Reward/Risk By Stop Type</h2>{_table(payload.get('reward_risk_framework', {}))}"
        f"<h2>Timeframes</h2>{_rows(payload.get('analysis_timeframes', []))}"
        f"<h2>Event Reaction</h2>{_table(payload.get('event_reaction', {}))}"
        f"<h2>Volatility/Beta</h2>{_table(payload.get('volatility_profile', {}))}"
        f"<h2>Precision Policy</h2>{_table(payload.get('precision_policy', {}))}"
        f"<h2>Warnings</h2><ul>{''.join(f'<li>{html.escape(str(item))}</li>' for item in payload.get('warnings', [])) or '<li>None</li>'}</ul>"
        "</body></html>"
    )


def render_quality_html(payload: dict[str, Any]) -> str:
    failures = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("failures", [])) or "<li>None</li>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None</li>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Semantics Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}.bad{color:#b91c1c}.warn{color:#92400e}</style></head><body>"
        f"<h1>Qavorel Semantics Quality</h1><p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p>"
        f"<h2 class='bad'>Failures</h2><ul>{failures}</ul><h2 class='warn'>Warnings</h2><ul>{warnings}</ul></body></html>"
    )


def render_audit_html(title: str, payload: dict[str, Any]) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>body{{font-family:Arial,sans-serif;margin:24px;color:#111827}}pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e5e7eb;padding:14px}}</style></head><body>"
        f"<h1>{html.escape(title)}</h1><pre>{html.escape(json.dumps(payload, indent=2, sort_keys=True, default=str))}</pre></body></html>"
    )


def _table(data: dict[str, Any]) -> str:
    rows = []
    for key, value in data.items():
        if isinstance(value, (dict, list)):
            value = json.dumps(value, default=str)[:1200]
        rows.append(f"<tr><th>{html.escape(str(key).replace('_', ' ').title())}</th><td>{html.escape(str(value))}</td></tr>")
    return f"<table>{''.join(rows)}</table>"


def _rows(items: list[Any]) -> str:
    if not items:
        return "<p>Unavailable.</p>"
    headers = ["timeframe", "view", "action", "stop_type", "stop_level", "reward_risk", "risk_note"]
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(item.get(key, '')))}</td>" for key in headers) + "</tr>" for item in items if isinstance(item, dict))
    return f"<table><thead><tr>{''.join(f'<th>{html.escape(key)}</th>' for key in headers)}</tr></thead><tbody>{body}</tbody></table>"
