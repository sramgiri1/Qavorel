"""Sandbox paper outcome tracking for MFE/MAE and forward windows."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata

from .sandbox_paper_ledger import compute_positions
from .sandbox_portfolio_attribution import _fetch_quotes

OUT = Path("projects/alphahunter/output/trading/sandbox_paper")
OUTCOMES_JSON = OUT / "latest_sandbox_outcomes.json"
OUTCOMES_HTML = OUT / "latest_sandbox_outcomes.html"


def refresh_sandbox_outcomes(*, refresh_quotes: bool = True) -> dict[str, Any]:
    positions = [item for item in compute_positions() if int(item.get("net_quantity") or 0) > 0]
    quotes = _fetch_quotes([item["ticker"] for item in positions]) if refresh_quotes else {}
    outcomes: list[dict[str, Any]] = []
    for pos in positions:
        ticker = str(pos.get("ticker") or "").upper()
        entry = _number(pos.get("average_buy_price") or pos.get("last_buy_price"))
        last = _number((quotes.get(ticker) or {}).get("last_price")) or _number(pos.get("last_buy_price")) or entry
        target_1 = _number(pos.get("target_1"))
        target_2 = _number(pos.get("target_2"))
        invalidation = _number(pos.get("invalidation"))
        risk = (entry - invalidation) if entry is not None and invalidation is not None else None
        favorable = (last - entry) if entry is not None and last is not None else None
        adverse = favorable if favorable is not None and favorable < 0 else 0.0
        mfe = favorable if favorable is not None and favorable > 0 else 0.0
        outcomes.append(
            {
                "ticker": ticker,
                "entry_price": entry,
                "last_price": last,
                "quote_source": (quotes.get(ticker) or {}).get("provider") or pos.get("quote_provider") or "local_ledger_fallback",
                "mfe": round(mfe, 2) if mfe is not None else None,
                "mae": round(adverse, 2) if adverse is not None else None,
                "mfe_pct": _pct(mfe, entry) if entry else None,
                "mae_pct": _pct(adverse, entry) if entry else None,
                "mfe_in_r": round(mfe / risk, 2) if risk and risk > 0 else None,
                "mae_in_r": round(adverse / risk, 2) if risk and risk > 0 else None,
                "target_1_touched": bool(last is not None and target_1 is not None and last >= target_1),
                "target_2_touched": bool(last is not None and target_2 is not None and last >= target_2),
                "invalidation_touched": bool(last is not None and invalidation is not None and last <= invalidation),
                "time_to_target_1": "pending",
                "time_to_invalidation": "pending",
                "forward_returns": {
                    "intraday": _pct((last - entry), entry) if entry and last is not None else None,
                    "1D": "pending",
                    "3D": "pending",
                    "5D": "pending",
                    "10D": "pending",
                    "21D": "pending",
                },
                "fill_assumption": pos.get("fill_assumption") or "Sandbox orders are assumed filled locally for paper-performance tracking.",
            }
        )
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "environment": "sandbox",
        "status": "initialized" if outcomes else "no_open_positions",
        "outcomes": outcomes,
        "notes": ["Current P/L is too early to judge. Outcome windows are pending until enough forward data exists."],
    }
    write_sandbox_outcome_outputs(payload)
    return payload


def write_sandbox_outcome_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    OUTCOMES_JSON.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    OUTCOMES_HTML.write_text(render_sandbox_outcomes_html(safe), encoding="utf-8")
    return {"json": str(OUTCOMES_JSON), "html": str(OUTCOMES_HTML)}


def render_sandbox_outcomes_html(payload: dict[str, Any]) -> str:
    rows = ""
    for item in payload.get("outcomes", []):
        rows += (
            "<tr>"
            f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
            f"<td>{_money(item.get('entry_price'))}</td>"
            f"<td>{_money(item.get('last_price'))}</td>"
            f"<td>{_money(item.get('mfe'))}</td>"
            f"<td>{_money(item.get('mae'))}</td>"
            f"<td>{_percent(item.get('mfe_pct'))}</td>"
            f"<td>{_percent(item.get('mae_pct'))}</td>"
            f"<td>{html.escape(str(item.get('mfe_in_r') or ''))}</td>"
            f"<td>{html.escape(str(item.get('mae_in_r') or ''))}</td>"
            f"<td>{html.escape(str(item.get('target_1_touched')))}</td>"
            f"<td>{html.escape(str(item.get('invalidation_touched')))}</td>"
            f"<td>{html.escape(str(item.get('quote_source') or ''))}</td>"
            "</tr>"
        )
    rows = rows or "<tr><td colspan='12'>No open sandbox outcomes.</td></tr>"
    notes = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("notes", []))
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Sandbox Outcomes</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}.note{background:#eef2ff;border:1px solid #c7d2fe;border-radius:8px;padding:10px}</style>"
        f"</head><body><h1>{PRODUCT_BRAND} Sandbox Outcome Tracker</h1><div class='note'><ul>{notes}</ul></div>"
        "<table><thead><tr><th>Ticker</th><th>Entry</th><th>Last</th><th>MFE</th><th>MAE</th><th>MFE %</th><th>MAE %</th><th>MFE R</th><th>MAE R</th><th>T1 Touched</th><th>Invalidation Touched</th><th>Quote Source</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def _pct(value: float | None, denominator: float | None) -> float | None:
    if value is None or not denominator:
        return None
    return round((float(value) / float(denominator)) * 100.0, 2)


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
