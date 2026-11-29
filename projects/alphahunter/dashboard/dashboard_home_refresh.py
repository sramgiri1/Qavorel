"""Safe Home data refresh orchestration for the Qavorel dashboard."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.market_pulse.market_pulse_loader import refresh_market_pulse


OUT = Path("projects/alphahunter/output/dashboard/home_refresh")


def refresh_home_data(*, provider_mode: str = "live", refresh_scope: str = "home_default") -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    requested_at = _utc_now()
    stages: list[dict[str, Any]] = []
    warnings: list[str] = []
    errors: list[str] = []
    output_paths: dict[str, str] = {}

    market_payload: dict[str, Any] = {}
    try:
        stages.append(_stage("market_pulse", "running", "Refreshing SPY, indexes, movers, losers, and news."))
        market_payload = refresh_market_pulse(provider_mode=provider_mode)
        stages[-1] = _stage("market_pulse", "completed", "Market pulse artifacts refreshed.")
        output_paths["market_pulse"] = "projects/alphahunter/output/nightly/market_pulse/latest_market_pulse.html"
        warnings.extend(str(w) for w in market_payload.get("warnings", []))
        errors.extend(str(e) for e in market_payload.get("errors", []))
    except Exception as exc:
        stages[-1] = _stage("market_pulse", "failed", str(exc))
        errors.append(f"market_pulse failed: {exc}")

    stages.append(_stage("sandbox_pl", "completed", "Sandbox P/L will be read from latest portfolio artifact; no order workflow was run."))
    stages.append(_stage("live_pl", "completed", "Live P/L is N/A while live trading is locked."))
    stages.append(_stage("provider_summary", "completed", "Provider freshness summary will be rebuilt from dashboard artifacts."))
    status = "completed_with_warnings" if warnings or errors else "completed"
    payload = {
        "run_id": f"home-refresh-{requested_at.replace(':', '').replace('-', '')}",
        "action_type": "refresh_home_data",
        "requested_at": requested_at,
        "completed_at": _utc_now(),
        "status": status,
        "refresh_scope": refresh_scope,
        "provider_mode": provider_mode,
        "stages": stages,
        "quote_calls_used": market_payload.get("provider_calls_used", 0),
        "news_calls_used": len(market_payload.get("market_news", [])) + len(market_payload.get("sp500_news", [])) + len(market_payload.get("sector_news", [])),
        "provider_calls_used": market_payload.get("provider_calls_used", 0),
        "broker_place_called": False,
        "production_place_called": False,
        "live_orders_placed": 0,
        "warnings": warnings,
        "errors": errors,
        "output_paths": output_paths,
    }
    (OUT / "latest_home_refresh_status.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_status_html(payload)
    return payload


def _stage(name: str, status: str, message: str) -> dict[str, str]:
    return {"stage": name, "status": status, "message": message}


def _write_status_html(payload: dict[str, Any]) -> None:
    import html

    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('stage')))}</td>"
        f"<td>{html.escape(str(item.get('status')))}</td>"
        f"<td>{html.escape(str(item.get('message')))}</td>"
        "</tr>"
        for item in payload.get("stages", [])
    )
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    errors = "".join(f"<li>{html.escape(str(e))}</li>" for e in payload.get("errors", []))
    (OUT / "latest_home_refresh_status.html").write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Home Refresh</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        f"<h1>Home Refresh: {html.escape(str(payload.get('status')))}</h1>"
        f"<p>Requested {html.escape(str(payload.get('requested_at')))}; completed {html.escape(str(payload.get('completed_at')))}.</p>"
        f"<table><thead><tr><th>Stage</th><th>Status</th><th>Message</th></tr></thead><tbody>{rows}</tbody></table>"
        f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul><h2>Errors</h2><ul>{errors or '<li>None</li>'}</ul>"
        "</body></html>",
        encoding="utf-8",
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safely refresh Qavorel Home market data.")
    parser.add_argument("--provider-mode", default="live")
    parser.add_argument("--refresh-scope", default="home_default")
    args = parser.parse_args(argv)
    payload = refresh_home_data(provider_mode=args.provider_mode, refresh_scope=args.refresh_scope)
    print(json.dumps({"status": payload["status"], "home_refresh_html": "projects/alphahunter/output/dashboard/home_refresh/latest_home_refresh_status.html", "warnings": payload.get("warnings", []), "errors": payload.get("errors", [])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
