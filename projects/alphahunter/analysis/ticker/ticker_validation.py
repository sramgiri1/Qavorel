"""Global ticker-analysis validation status."""

from __future__ import annotations

import html
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata

from .ticker_event_date_validation import validate_ticker_event_date
from .ticker_reward_risk_validation import validate_reward_risk


@dataclass
class TickerAnalysisValidationStatus:
    ticker: str
    generated_at: str
    validation_status: str = "passed"
    fatal_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing_inputs: list[str] = field(default_factory=list)
    stale_inputs: list[str] = field(default_factory=list)
    inconsistent_fields: list[str] = field(default_factory=list)
    calculation_errors: list[str] = field(default_factory=list)
    non_meaningful_metrics: list[str] = field(default_factory=list)
    gating_impacts: list[str] = field(default_factory=list)
    first_failed_rule: str | None = None
    first_failed_rule_reason: str | None = None
    can_show_research_view: bool = True
    can_show_execution_readiness: bool = False
    can_feed_scanner: bool = True
    can_feed_execution_fill: bool = False
    manual_review_required: bool = False
    validation_summary: str = "Validation passed."
    event_date_validation: dict[str, Any] = field(default_factory=dict)
    reward_risk_validation: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {**brand_metadata(), **asdict(self)}


def build_ticker_validation_status(payload: dict[str, Any]) -> TickerAnalysisValidationStatus:
    ticker = str((payload.get("ticker_resolution", {}) or {}).get("resolved_symbol") or payload.get("input") or "").upper()
    generated_at = str(payload.get("generated_at") or "")
    earnings = payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    fundamentals = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    source = payload.get("source_confidence", {}) if isinstance(payload.get("source_confidence"), dict) else {}
    fib = payload.get("fibonacci", {}) if isinstance(payload.get("fibonacci"), dict) else {}
    charts = payload.get("charts", {}) if isinstance(payload.get("charts"), dict) else {}
    analyst = payload.get("analyst_forecasts", {}) if isinstance(payload.get("analyst_forecasts"), dict) else {}
    ownership = payload.get("ownership_profile", {}) if isinstance(payload.get("ownership_profile"), dict) else {}
    peers = payload.get("peer_comparison", {}) if isinstance(payload.get("peer_comparison"), dict) else {}
    sentiment = payload.get("sentiment_evidence", {}) if isinstance(payload.get("sentiment_evidence"), dict) else {}

    fatal: list[str] = []
    warnings: list[str] = [str(item) for item in payload.get("warnings", []) if item]
    missing: list[str] = []
    stale: list[str] = []
    inconsistent: list[str] = []
    non_meaningful: list[str] = list(fundamentals.get("non_meaningful_metrics") or [])
    gating: list[str] = []

    event = validate_ticker_event_date(earnings, generated_at=generated_at)
    if event.event_data_status == "stale_provider_date":
        stale.append("next_earnings_date")
        warnings.extend(event.warnings)
        gating.append("stale provider earnings date is warning/manual-review, not future earnings block")
    elif event.event_gate_blocks_execution:
        gating.append("future_or_same_day_earnings_event_blocks_execution")
    if event.manual_review_required:
        warnings.append(event.event_gate_reason)

    rr = validate_reward_risk(setup, semantics)
    if rr.calculation_errors:
        fatal.extend(rr.calculation_errors)
        inconsistent.append("reward_risk_from_current")
    warnings.extend(rr.warnings)

    if setup.get("plan_status") == "complete":
        trigger = setup.get("breakout_trigger")
        activation = str(setup.get("activation_trigger") or "")
        if trigger is not None:
            rounded = f"{float(trigger):.2f}"
            if activation and rounded not in activation:
                inconsistent.append("breakout_trigger_activation_text")
                warnings.append("Breakout trigger card and activation text differ after rounding.")
    if fundamentals.get("status") == "available":
        if fundamentals.get("peg") is not None and "peg" in non_meaningful:
            fatal.append("PEG shown despite non-meaningful EPS growth.")
        if fundamentals.get("debt_to_equity") is not None and not fundamentals.get("debt_to_equity_unit"):
            fatal.append("Debt/Equity unit missing.")

    _missing_if_unavailable(missing, "peer comparison", peers)
    _missing_if_unavailable(missing, "analyst data", analyst)
    _missing_if_unavailable(missing, "ownership data", ownership)
    if sentiment.get("ticker_vs_sector_relative_strength") in {None, "", "unavailable"}:
        missing.append("ticker-vs-sector unavailable")
    if analyst.get("recent_target_changes") is None:
        missing.append("recent target changes unavailable")
    if analyst.get("recent_upgrades_downgrades") is None:
        missing.append("recent upgrades/downgrades unavailable")
    if analyst.get("revenue_forecast") is None:
        missing.append("revenue forecast unavailable")
    if earnings.get("last_eps_result") is None:
        missing.append("last earnings fields unavailable")
    if source:
        for group, data in source.items():
            if isinstance(data, dict) and data.get("freshness") == "provider_latest" and not data.get("provider_as_of_date"):
                warnings.append(f"{group} freshness is provider latest; exact as-of unavailable.")
    if fib:
        chart_generated = bool((charts.get("charts") or []))
        fib_valid = bool(fib.get("context") or fib.get("nearest_level_label"))
        if chart_generated and not fib_valid:
            warnings.append("Fibonacci chart generated but validated Fibonacci context is unavailable.")
            missing.append("Fibonacci context unavailable")
    if not setup.get("tactical_invalidation"):
        missing.append("swing/tactical invalidation unavailable")

    manual_review = bool(fatal or warnings or missing or stale or event.manual_review_required)
    status = "failed" if fatal else "warning" if warnings or missing or stale or non_meaningful else "passed"
    first_rule = None
    first_reason = None
    if fatal:
        first_reason = fatal[0]
        first_rule = first_reason.split(":")[0].strip()
    elif stale:
        first_rule = "stale_provider_event_date"
        first_reason = event.event_gate_reason
    elif missing:
        first_rule = "missing_inputs"
        first_reason = missing[0]
    summary = (
        "Validation failed; candidate remains visible for research but execution-fill must reject until repaired."
        if status == "failed"
        else "Validation warnings present; candidate remains visible with manual review."
        if status == "warning"
        else "Validation passed."
    )
    return TickerAnalysisValidationStatus(
        ticker=ticker,
        generated_at=generated_at,
        validation_status=status,
        fatal_errors=sorted(set(fatal)),
        warnings=sorted(set(warnings)),
        missing_inputs=sorted(set(missing)),
        stale_inputs=sorted(set(stale)),
        inconsistent_fields=sorted(set(inconsistent)),
        calculation_errors=sorted(set(rr.calculation_errors)),
        non_meaningful_metrics=sorted(set(non_meaningful)),
        gating_impacts=sorted(set(gating)),
        first_failed_rule=first_rule,
        first_failed_rule_reason=first_reason,
        can_show_research_view=True,
        can_show_execution_readiness=status == "passed",
        can_feed_scanner=True,
        can_feed_execution_fill=status == "passed",
        manual_review_required=manual_review,
        validation_summary=summary,
        event_date_validation=event.to_dict(),
        reward_risk_validation=rr.to_dict(),
    )


def apply_validation_to_payload(payload: dict[str, Any], status: TickerAnalysisValidationStatus | dict[str, Any]) -> None:
    data = status.to_dict() if hasattr(status, "to_dict") else dict(status)
    payload["ticker_validation_status"] = data
    payload["validation_status"] = data.get("validation_status")
    payload["validation_failed"] = data.get("validation_status") == "failed"
    payload["scanner_suppressed"] = False
    payload["research_display_allowed"] = True
    payload["execution_blocked_by_validation"] = data.get("validation_status") == "failed"
    payload["manual_review_required"] = bool(data.get("manual_review_required"))
    payload.setdefault("warnings", [])
    payload["warnings"] = sorted(set([str(item) for item in payload.get("warnings", []) if item] + data.get("warnings", []) + data.get("missing_inputs", [])))
    if data.get("validation_status") == "failed":
        verdict = payload.setdefault("verdict", {})
        verdict["setup_action"] = "Validation Review"
        verdict["execution_readiness"] = "Research Only - validation failed"
        verdict["reason_summary"] = data.get("first_failed_rule_reason") or data.get("validation_summary")
        if isinstance(payload.get("decision_semantics"), dict):
            payload["decision_semantics"]["trade_action"] = "Validation Review"
            payload["decision_semantics"]["execution_readiness"] = "Research Only - validation failed"
            payload["decision_semantics"]["reason_summary"] = data.get("first_failed_rule_reason") or data.get("validation_summary")


def write_validation_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    status = payload.get("ticker_validation_status") if isinstance(payload.get("ticker_validation_status"), dict) else build_ticker_validation_status(payload).to_dict()
    json_path = output_dir / "latest_ticker_validation_status.json"
    html_path = output_dir / "latest_ticker_validation_status.html"
    json_path.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_validation_html(status), encoding="utf-8")
    return {"validation_json": str(json_path), "validation_html": str(html_path)}


def render_validation_html(status: dict[str, Any]) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Ticker Validation</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}.bad{color:#991b1b}.warn{color:#92400e}"
        "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        f"<h1>Qavorel Ticker Validation - {html.escape(str(status.get('ticker') or ''))}</h1>"
        f"<p>Status: <strong>{html.escape(str(status.get('validation_status')))}</strong></p>"
        f"<p>{html.escape(str(status.get('validation_summary') or ''))}</p>"
        f"{_list('Fatal Errors', status.get('fatal_errors'), 'bad')}"
        f"{_list('Warnings', status.get('warnings'), 'warn')}"
        f"{_list('Missing Inputs', status.get('missing_inputs'), 'warn')}"
        f"{_list('Stale Inputs', status.get('stale_inputs'), 'warn')}"
        "<h2>Execution Impact</h2>"
        f"<table><tr><th>First failed rule</th><td>{html.escape(str(status.get('first_failed_rule') or 'None'))}</td></tr>"
        f"<tr><th>Reason</th><td>{html.escape(str(status.get('first_failed_rule_reason') or 'None'))}</td></tr>"
        f"<tr><th>Can feed scanner</th><td>{html.escape(str(status.get('can_feed_scanner')))}</td></tr>"
        f"<tr><th>Can feed execution fill</th><td>{html.escape(str(status.get('can_feed_execution_fill')))}</td></tr></table>"
        "</body></html>"
    )


def _list(title: str, values: Any, css: str) -> str:
    rows = "".join(f"<li>{html.escape(str(item))}</li>" for item in (values or [])) or "<li>None</li>"
    return f"<h2 class='{css}'>{html.escape(title)}</h2><ul>{rows}</ul>"


def _missing_if_unavailable(missing: list[str], label: str, section: dict[str, Any]) -> None:
    if section.get("status") in {"unavailable", "disabled"}:
        missing.append(f"{label} unavailable")
