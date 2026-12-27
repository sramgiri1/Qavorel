"""Self-contained production preview-only pipeline."""

from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.trading.runtime_config import resolve_trading_automation_config_path
from projects.alphahunter.automation.emailer import Emailer
from projects.alphahunter.automation.smart_profiles.profile_preflight import run_profile_preflight, write_profile_failure
from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerOrderError, BrokerSafetyError
from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.broker.etrade.etrade_account_selection import resolve_account_id_key
from projects.alphahunter.broker.etrade.etrade_client import ETradeClient
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.broker.etrade.etrade_orders import preview_order
from projects.alphahunter.broker.etrade.etrade_token_store import load_token
from projects.alphahunter.broker.etrade.etrade_types import ETradeOrderTicket
from projects.alphahunter.nightly.news_catalysts.news_config import NewsCatalystConfig
from projects.alphahunter.nightly.news_catalysts.news_integration import run_news_catalyst_gate_for_candidates
from projects.alphahunter.trading.execution_fill.execution_candidate_loader import order_candidates
from projects.alphahunter.trading.execution_fill.execution_fill_config import request_for_production_preview
from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill

from .live_canary_dry_run import write_live_canary_dry_run_outputs
from .production_preview_email import (
    production_preview_inline_images,
    production_preview_subject,
    render_production_preview_html,
    render_production_preview_text,
    write_production_preview_email_preview,
)
from .production_preview_drill import append_preview_drill_history, write_no_place_enforcement
from .canonical_execution_pipeline import CANONICAL_STAGES
from .production_preview_ticket_builder import ProductionPreviewTicket, build_production_preview_ticket

OUT = Path("projects/alphahunter/output/trading/production_preview")
DEFAULT_DIGEST_JSON = Path("projects/alphahunter/output/automation/digests/latest_email_digest.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel production preview-only pipeline")
    parser.add_argument("--config", default=None, help="Explicit local automation config. Defaults to automation_config.json or QAVOREL_AUTOMATION_CONFIG.")
    parser.add_argument("--digest-json")
    parser.add_argument("--prod-preview-source", choices=["fresh-run-ready-now", "latest-ready-now"], default="fresh-run-ready-now")
    parser.add_argument("--prod-preview-max-candidates", type=int, default=1)
    parser.add_argument("--prod-preview-quantity", type=int, default=1)
    parser.add_argument("--prod-preview-symbol")
    parser.add_argument("--send-email", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--profile-name", default="prod-preview-1")
    parser.add_argument("--allow-prod-preview-with-news-unavailable", action="store_true")
    args = parser.parse_args(argv)
    config = load_config(resolve_trading_automation_config_path(args.config))
    payload = run_production_preview_pipeline(
        config,
        digest_json_path=args.digest_json,
        source=args.prod_preview_source,
        max_candidates=args.prod_preview_max_candidates,
        quantity=args.prod_preview_quantity,
        symbol=args.prod_preview_symbol,
        send_email=args.send_email,
        dry_run=args.dry_run,
        profile_name=args.profile_name,
        allow_news_unavailable=bool(args.allow_prod_preview_with_news_unavailable),
    )
    print(f"Production preview: {payload.get('status')}")
    return 0 if payload.get("status") not in {"failed", "blocked"} else 2


def run_production_preview_pipeline(
    automation_config: dict[str, Any],
    *,
    digest_json_path: str | Path | None = None,
    run_id: str | None = None,
    source: str = "fresh-run-ready-now",
    max_candidates: int = 1,
    quantity: int = 1,
    symbol: str | None = None,
    send_email: bool = True,
    dry_run: bool = False,
    client: Any | None = None,
    preflight_payload: dict[str, Any] | None = None,
    profile_name: str = "prod-preview-1",
    allow_news_unavailable: bool = False,
) -> dict[str, Any]:
    run_id = run_id or _run_id()
    payload: dict[str, Any] = {
        "generated_at": _now(),
        "run_id": run_id,
        "profile": profile_name,
        "status": "blocked",
        "environment": "production_preview_only",
        "source": source,
        "quantity": quantity,
        "canonical_stages": list(CANONICAL_STAGES),
        "production_place_called": False,
        "live_order_placed": False,
        "preview_succeeded_count": 0,
        "warnings": [],
        "errors": [],
    }
    if allow_news_unavailable:
        payload["warnings"].append("Production preview news-unavailable override is enabled by explicit flag.")
    write_audit_event("production_preview_profile_started", environment="production", status="started", details={"run_id": run_id, "source": source})
    _write_profile_audit(profile_name, "started", payload)
    write_audit_event("production_place_blocked_by_profile", environment="production", status="blocked", details={"run_id": run_id, "production_place_called": False})
    try:
        preflight = preflight_payload or run_profile_preflight(profile_name=profile_name, execution_mode="production_preview", auto_recover=not dry_run)
        payload["preflight"] = preflight
        if preflight.get("status") == "failed":
            payload["status"] = "blocked"
            payload["errors"].extend(preflight.get("errors", []))
            write_audit_event("production_preview_preflight_failed", environment="production", status="blocked", details={"errors": payload["errors"][:5], "production_place_called": False})
            _write_profile_audit(profile_name, "preflight_failed", payload)
            _write_outputs(payload)
            paths = write_no_place_enforcement(payload)
            payload.setdefault("output_paths", {}).update(paths)
            _write_failure(payload, "preflight")
            return redact(payload)
        write_audit_event("production_preview_preflight_passed", environment="production", status="succeeded")
        _write_profile_audit(profile_name, "preflight_passed", payload)
        candidates = _load_candidate_rows(digest_json_path=digest_json_path, source=source)
        if symbol:
            wanted = symbol.upper().strip()
            candidates = [item for item in candidates if str(item.get("row", {}).get("ticker") or "").upper() == wanted]
        if not candidates:
            raise BrokerOrderError("No production-preview candidates were available.")
        fill_request = request_for_production_preview(
            run_id=run_id,
            profile_name=profile_name,
            target_ticket_count=1,
            quantity=quantity,
            selection_mode=str(automation_config.get("_selection_mode") or automation_config.get("selection_mode") or "live-first"),
            preflight_errors=[],
        )
        fill_request.max_total_candidates = max(1, int(max_candidates or 1))
        fill_result = run_execution_fill(
            fill_request,
            candidates,
            automation_config=automation_config,
            quote_validator=_production_execution_quote_validator,
            news_validator=_production_execution_news_validator,
            ticket_builder=_production_execution_ticket_builder(allow_news_unavailable=allow_news_unavailable),
            account_id_key_source=str((payload.get("preflight") or {}).get("production_account_id_key_status", {}).get("source") or "production"),
        )
        payload["execution_fill"] = fill_result.to_dict()
        payload["execution_fill_status"] = fill_result.terminal_status
        if not fill_result.tickets_for_broker:
            raise BrokerOrderError(f"Execution fill did not produce a production-preview ticket: {fill_result.terminal_status}")
        ticket = fill_result.tickets_for_broker[0]
        payload["ticket"] = ticket.to_dict()
        write_audit_event("production_preview_ticket_created", environment="production", status="created", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price})
        _write_profile_audit(profile_name, "ticket_created", payload)
        if dry_run:
            payload["status"] = "dry_run"
            payload["preview_status"] = "not_requested_dry_run"
            paths = _write_outputs(payload)
            payload["output_paths"] = paths
            payload["output_paths"].update(write_no_place_enforcement(payload))
            return redact(payload)
        broker_config = _production_preview_broker_config()
        account_id_key = resolve_account_id_key(environment="production", required=True)
        token = load_token(config=broker_config)
        active = client or ETradeClient(broker_config, token=token)
        order_ticket = ETradeOrderTicket(
            symbol=ticket.ticker,
            quantity=ticket.quantity,
            limit_price=ticket.limit_price,
            order_action="BUY",
            price_type="LIMIT",
            security_type="EQ",
            market_session="REGULAR",
            order_term="GOOD_FOR_DAY",
        )
        write_audit_event("production_preview_requested", environment="production", status="requested", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "production_place_called": False})
        _write_profile_audit(profile_name, "preview_requested", payload)
        preview = preview_order(active, account_id_key, order_ticket, broker_config).to_dict()
        if hasattr(active, "paths"):
            payload["broker_request_paths"] = [str(path) for path in getattr(active, "paths", [])]
        payload.update(
            {
                "status": "completed",
                "preview_status": preview.get("status") or "unknown",
                "preview_id": preview.get("preview_id"),
                "broker_messages": preview.get("messages", []),
                "preview_request_redacted": redact(order_ticket.to_dict()),
                "preview_response_redacted": redact(preview),
                "preview_succeeded_count": 1,
                "estimated_order_value": round(ticket.quantity * ticket.limit_price, 2),
                "production_place_called": False,
                "live_order_placed": False,
            }
        )
        write_audit_event("production_preview_succeeded", environment="production", status="succeeded", details={"ticker": ticket.ticker, "quantity": ticket.quantity, "limit_price": ticket.limit_price, "preview_status": payload["preview_status"], "production_place_called": False, "live_order_placed": False})
        _write_profile_audit(profile_name, "preview_succeeded", payload)
    except Exception as exc:
        payload["status"] = "failed"
        payload["preview_status"] = "failed"
        payload["errors"].append(f"{type(exc).__name__}: {exc}")
        write_audit_event("production_preview_failed", environment="production", status="failed", message=type(exc).__name__, details={"production_place_called": False, "live_order_placed": False})
        _write_profile_audit(profile_name, "preview_failed", payload)
        _write_failure(payload, "production_preview")
    paths = _write_outputs(payload)
    payload["output_paths"] = paths
    payload["output_paths"].update(write_no_place_enforcement(payload))
    if profile_name in {"prod-preview-drill-1", "live-canary-dry-run"}:
        payload["output_paths"].update(append_preview_drill_history(payload))
    if profile_name == "live-canary-dry-run":
        payload["output_paths"].update(write_live_canary_dry_run_outputs(payload))
    _write_profile_audit(profile_name, "completed", payload)
    email_paths = write_production_preview_email_preview(payload)
    payload.setdefault("output_paths", {}).update(email_paths)
    if send_email:
        text = render_production_preview_text(payload)
        html_body = render_production_preview_html(payload)
        email_result = Emailer(automation_config).send_email(
            production_preview_subject(payload),
            text,
            dry_run=dry_run,
            html_body=html_body,
            plain_text=text,
            inline_images=production_preview_inline_images(payload),
        )
        payload["email_result"] = email_result
        if email_result.get("success"):
            write_audit_event("production_preview_email_sent", environment="production", status="succeeded")
    _write_outputs(payload)
    return redact(payload)


def _production_preview_broker_config() -> dict[str, Any]:
    cfg = load_etrade_config()
    cfg["enabled"] = True
    cfg["environment"] = "production"
    cfg["mode"] = "production_preview_only"
    cfg["allow_read_only"] = True
    cfg["allow_sandbox_preview"] = False
    cfg["allow_sandbox_place"] = False
    cfg["allow_production_preview"] = True
    cfg["allow_live_place"] = False
    cfg["allow_market_orders"] = False
    cfg["allow_options"] = False
    cfg["allow_short_selling"] = False
    cfg["kill_switch_enabled"] = True
    return cfg


def _load_candidate_rows(*, digest_json_path: str | Path | None, source: str) -> list[dict[str, Any]]:
    path = Path(digest_json_path) if digest_json_path else DEFAULT_DIGEST_JSON
    if not path.exists():
        raise BrokerOrderError(f"Production preview source {source} has no digest JSON at {path}.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    from projects.alphahunter.trading.stale_report_gate import assert_report_actionable

    assert_report_actionable(payload if isinstance(payload, dict) else {}, path=path)
    rows: list[dict[str, Any]] = []
    section_map = {
        "sp500_top5": ("S&P 500 Ready Setup", "fresh_quote_refreshed_setup"),
        "emerging_leaders": ("Emerging Ready Entry", "fresh_emerging_ranked"),
        "research_plans": ("Market Ready Setup", "repaired_research_plan"),
        "earnings_candidates": ("Earnings Calendar Candidate", "fresh_technical_composite"),
    }
    for section in payload.get("sections", []):
        if not isinstance(section, dict):
            continue
        mapped = section_map.get(str(section.get("section_id") or ""))
        if not mapped:
            continue
        section_name, source_pool = mapped
        for index, item in enumerate(section.get("items", []), start=1):
            if isinstance(item, dict):
                rows.append({"source_section": section_name, "source_pool": source_pool, "source_type": source_pool, "source_rank": index, "row": dict(item)})
    return order_candidates(_dedupe_candidates(rows), selection_mode="live-first")


def _apply_final_quote_validation(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    from projects.alphahunter.trading.sandbox_paper_pipeline import _apply_quote_validation

    quote_config = dict(config)
    quote_config["require_sandbox_quote_validation"] = True
    quote_config["_provider_mode"] = quote_config.get("_provider_mode") or "live"
    _apply_quote_validation(candidates, quote_config)


def _apply_news_if_missing(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    rows = [item.get("row") for item in candidates if isinstance(item.get("row"), dict)]
    missing = [
        row
        for row in rows
        if str(row.get("news_gate_status") or "").lower() in {"", "stale", "unavailable"}
    ]
    if not missing:
        return
    for row in missing:
        row["news_refresh_attempted"] = True
        row["catalyst_action_before_refresh"] = row.get("catalyst_action")
    news_config = NewsCatalystConfig(
        enabled=True,
        provider=str(config.get("_news_provider") or "auto"),
        provider_mode=str(config.get("_provider_mode") or "live"),
        max_news_calls=int(config.get("_max_news_calls") or config.get("max_news_calls") or 25),
        require_news_for_sandbox=True,
    )
    run_news_catalyst_gate_for_candidates(missing, config=news_config, provider_config=config)
    for row in missing:
        status = str(row.get("news_gate_status") or "").lower()
        row["news_refresh_succeeded"] = status not in {"", "stale", "unavailable"}
        row["catalyst_action_after_refresh"] = row.get("catalyst_action")
        if not row["news_refresh_succeeded"]:
            row["news_refresh_failure_reason"] = row.get("news_gate_reason") or row.get("news_provider_status") or "news_refresh_unavailable"


def _production_execution_quote_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    _apply_final_quote_validation(candidates, config)


def _production_execution_news_validator(candidates: list[dict[str, Any]], config: dict[str, Any]) -> None:
    _apply_news_if_missing(candidates, config)


def _production_execution_ticket_builder(*, allow_news_unavailable: bool = False):
    def _builder(row: dict[str, Any], run_id: str, source_section: str, quantity: int, account_id_key_source: str) -> ProductionPreviewTicket:
        return build_production_preview_ticket(
            row,
            run_id=run_id,
            source_section=source_section,
            quantity=quantity,
            account_id_key_source=account_id_key_source,
            allow_news_unavailable=allow_news_unavailable,
        )

    return _builder


def _write_outputs(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = redact(payload)
    json_path = OUT / "latest_production_preview.json"
    html_path = OUT / "latest_production_preview.html"
    diag_path = OUT / "latest_production_preview_diagnostics.json"
    diag_html = OUT / "latest_production_preview_diagnostics.html"
    json_path.write_text(json.dumps(safe, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_preview_html(safe), encoding="utf-8")
    diagnostics = {
        "generated_at": payload.get("generated_at"),
        "status": payload.get("status"),
        "preflight_status": (payload.get("preflight") or {}).get("status") if isinstance(payload.get("preflight"), dict) else None,
        "production_place_called": False,
        "live_order_placed": False,
        "errors": payload.get("errors", []),
        "warnings": payload.get("warnings", []),
    }
    diag_path.write_text(json.dumps(redact(diagnostics), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    diag_html.write_text(_render_diagnostics_html(redact(diagnostics)), encoding="utf-8")
    return {
        "production_preview_json": str(json_path),
        "production_preview_html": str(html_path),
        "production_preview_diagnostics_json": str(diag_path),
        "production_preview_diagnostics_html": str(diag_html),
    }


def _write_failure(payload: dict[str, Any], stage: str) -> None:
    write_profile_failure(
        {
            "generated_at": _now(),
            "profile": payload.get("profile") or "prod-preview-1",
            "failed_stage": stage,
            "why_failed": payload.get("errors", []),
            "provider_call_occurred": False,
            "broker_call_occurred": bool((payload.get("preflight") or {}).get("broker_call_occurred")) if isinstance(payload.get("preflight"), dict) else False,
            "preview_occurred": bool(payload.get("preview_id")),
            "place_occurred": False,
            "next_command": (payload.get("preflight") or {}).get("next_command") if isinstance(payload.get("preflight"), dict) else "python3 -m projects.alphahunter.automation.run_premarket --profile-doctor",
        }
    )


def _write_profile_audit(profile_name: str, stage: str, payload: dict[str, Any]) -> None:
    event_map = {
        ("prod-preview-drill-1", "started"): "production_preview_drill_started",
        ("prod-preview-drill-1", "preflight_passed"): "production_preview_drill_preflight_passed",
        ("prod-preview-drill-1", "preflight_failed"): "production_preview_drill_preflight_failed",
        ("prod-preview-drill-1", "ticket_created"): "production_preview_drill_ticket_created",
        ("prod-preview-drill-1", "preview_requested"): "production_preview_drill_preview_requested",
        ("prod-preview-drill-1", "preview_succeeded"): "production_preview_drill_preview_succeeded",
        ("prod-preview-drill-1", "preview_failed"): "production_preview_drill_preview_failed",
        ("prod-preview-drill-1", "completed"): "production_preview_drill_completed",
        ("live-canary-dry-run", "started"): "live_canary_dry_run_started",
        ("live-canary-dry-run", "preview_requested"): "production_preview_drill_preview_requested",
        ("live-canary-dry-run", "preview_succeeded"): "production_preview_drill_preview_succeeded",
        ("live-canary-dry-run", "preview_failed"): "production_preview_drill_preview_failed",
        ("live-canary-dry-run", "completed"): "production_preview_drill_completed",
    }
    event = event_map.get((profile_name, stage))
    if not event:
        return
    write_audit_event(
        event,
        environment="production",
        status="blocked" if "failed" in stage else "succeeded" if stage in {"completed", "preview_succeeded", "preflight_passed"} else "info",
        details={
            "profile": profile_name,
            "run_id": payload.get("run_id"),
            "ticker": (payload.get("ticket") or {}).get("ticker") if isinstance(payload.get("ticket"), dict) else None,
            "production_place_called": False,
            "live_order_placed": False,
        },
    )


def _render_preview_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td><pre>{html.escape(json.dumps(value, indent=2, sort_keys=True) if isinstance(value, (dict, list)) else str(value))}</pre></td></tr>"
        for key, value in payload.items()
        if key not in {"preview_response_redacted"}
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Production Preview</title>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}pre{white-space:pre-wrap;margin:0}</style>"
        "</head><body><h1>Qavorel Production Preview</h1><p>Preview-only workflow. Production place called: false. Live order placed: false.</p>"
        f"<table>{rows}</table></body></html>"
    )


def _render_diagnostics_html(payload: dict[str, Any]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in payload.items())
    return f"<!doctype html><html><head><meta charset='utf-8'><title>Production Preview Diagnostics</title></head><body><h1>Production Preview Diagnostics</h1><table>{rows}</table></body></html>"


def _dedupe_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for row in rows:
        ticker = str(row.get("row", {}).get("ticker") or "").upper()
        if ticker and ticker not in seen:
            seen.add(ticker)
            output.append(row)
    return output


def _run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
