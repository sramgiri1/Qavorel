"""Preflight checks for safe dashboard actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .dashboard_action_security import bounded_int, sanitize_ticker, sanitize_ticker_list, validate_action_type
from .dashboard_action_store import read_preview_manifest
from .dashboard_action_types import LOCKED_ACTIONS


@dataclass
class DashboardActionPreflightResult:
    status: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    normalized_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "passed"


def preflight_dashboard_action(action_type: str, payload: dict[str, Any] | None) -> DashboardActionPreflightResult:
    payload = dict(payload or {})
    allowed, message = validate_action_type(action_type)
    if not allowed:
        status = "blocked" if action_type in LOCKED_ACTIONS else "failed"
        return DashboardActionPreflightResult(status=status, errors=[message], normalized_payload={})

    try:
        normalized = _normalize_payload(action_type, payload)
    except ValueError as exc:
        return DashboardActionPreflightResult(status="failed", errors=[str(exc)], normalized_payload={})

    if action_type == "production_preview":
        phrase = str(normalized.get("confirmation_phrase") or "").strip()
        if phrase != "PREVIEW PRODUCTION 1 ORDER":
            return DashboardActionPreflightResult(status="blocked", errors=["Production preview requires confirmation phrase: PREVIEW PRODUCTION 1 ORDER"], normalized_payload=normalized)

    if action_type == "sandbox_place_from_preview":
        return _preflight_place_from_preview(normalized, expected_mode="sandbox_preview", phrase_prefix="PLACE SANDBOX")

    if action_type == "sandbox_sell_place_from_preview":
        return _preflight_sell_from_preview(normalized)

    return DashboardActionPreflightResult(status="passed", normalized_payload=normalized)


def _normalize_payload(action_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    if action_type == "analyze_ticker":
        normalized["ticker"] = sanitize_ticker(payload.get("ticker") or "CRDO")
        normalized["period"] = str(payload.get("period") or "1Y")[:12]
        normalized["interval"] = str(payload.get("interval") or "1d")[:12]
        normalized["chart_pack"] = bool(payload.get("chart_pack", True))
        normalized["send_email"] = bool(payload.get("send_email", False))
    elif action_type in {"analyze_earnings_date", "post_event_earnings_recheck"}:
        normalized["earnings_date"] = _earnings_date(payload.get("earnings_date") or payload.get("date") or "tomorrow")
        normalized["earnings_session"] = _enum(payload.get("earnings_session") or payload.get("session") or "all", {"all", "premarket", "afterhours", "unknown"}, "earnings_session")
        normalized["earnings_calendar_source"] = _enum(payload.get("earnings_calendar_source") or payload.get("source") or "nasdaq", {"nasdaq", "fmp", "local-cache", "auto"}, "earnings_calendar_source")
        normalized["earnings_risk_mode"] = _enum(payload.get("earnings_risk_mode") or payload.get("risk_mode") or "conservative", {"conservative", "normal", "aggressive"}, "earnings_risk_mode")
        normalized["earnings_min_price"] = _bounded_float(payload.get("earnings_min_price") or payload.get("min_price"), default=5.0, minimum=0.5, maximum=5000.0, field="earnings_min_price")
        normalized["earnings_min_dollar_volume"] = _bounded_float(payload.get("earnings_min_dollar_volume") or payload.get("min_dollar_volume"), default=10_000_000.0, minimum=0.0, maximum=10_000_000_000.0, field="earnings_min_dollar_volume")
        normalized["earnings_no_hold_through_event"] = bool(payload.get("earnings_no_hold_through_event", payload.get("no_hold_through_event", True)))
        normalized["earnings_include_unknown_time"] = bool(payload.get("earnings_include_unknown_time", payload.get("include_unknown_time", True)))
        normalized["provider_mode"] = str(payload.get("provider_mode") or "live")[:20]
    elif action_type in {"sandbox_preview", "sandbox_place_from_preview"}:
        normalized["target_orders"] = bounded_int(payload.get("target_orders"), default=5, minimum=1, maximum=25)
        quantity_value = payload.get("quantity")
        normalized["quantity"] = None if quantity_value in {None, "", "auto"} else bounded_int(quantity_value, default=10, minimum=1, maximum=500)
        normalized["exclude_existing_holdings"] = bool(payload.get("exclude_existing_holdings", True))
        normalized["require_news"] = bool(payload.get("require_news", True))
        normalized["require_sentiment"] = bool(payload.get("require_sentiment", True))
        normalized["allow_partial_preview"] = bool(payload.get("allow_partial_preview", True))
        normalized["allow_partial_execution_batch"] = bool(payload.get("allow_partial_execution_batch", True))
        normalized["selection_mode"] = _selection_mode(payload.get("selection_mode"))
    elif action_type in {"sandbox_sell_preview", "sandbox_sell_place_from_preview"}:
        normalized["tickers"] = sanitize_ticker_list(payload.get("tickers") or payload.get("ticker") or "")
        normalized["quantity"] = bounded_int(payload.get("quantity"), default=1, minimum=1, maximum=500)
        normalized["sell_source"] = str(payload.get("sell_source") or "local-ledger")[:40]
        normalized["limit_source"] = str(payload.get("limit_source") or "current-price")[:40]
        normalized["confirmation_phrase"] = str(payload.get("confirmation_phrase") or "")
    elif action_type.startswith("etrade_"):
        normalized["environment"] = _enum(payload.get("environment") or "sandbox", {"sandbox", "production"}, "environment")
        if action_type == "etrade_submit_oauth_verifier":
            normalized["flow_id"] = str(payload.get("flow_id") or "")[:80]
            normalized["verifier_code"] = str(payload.get("verifier_code") or "")[:40]
        elif action_type == "etrade_select_account":
            normalized["account_ref_id"] = str(payload.get("account_ref_id") or "")[:80]
        elif action_type == "etrade_test_quote":
            normalized["symbol"] = sanitize_ticker(payload.get("symbol") or "SPY")
        elif action_type in {"etrade_start_manual_oauth_login", "etrade_fix_connection"}:
            normalized["ttl_minutes"] = bounded_int(payload.get("ttl_minutes"), default=5, minimum=1, maximum=10)
    elif action_type in {
        "run_research",
        "run_earnings",
        "analyze_earnings_date",
        "post_event_earnings_recheck",
        "run_sentiment",
        "refresh_home_data",
        "refresh_market_data",
        "refresh_market_news",
        "refresh_sp500_news",
        "refresh_sector_news",
        "refresh_market_movers",
        "refresh_market_losers",
        "refresh_spy_quote",
        "refresh_sandbox_pl",
        "refresh_sentiment",
        "refresh_portfolio",
        "run_profile_doctor",
        "run_reliability_check",
        "refresh_dashboard",
        "live_canary_dry_run",
    }:
        normalized["selection_mode"] = _selection_mode(payload.get("selection_mode"))
        normalized["provider_mode"] = str(payload.get("provider_mode") or "live")[:20]
    if action_type in {"production_preview", "live_canary_dry_run"}:
        normalized["selection_mode"] = _selection_mode(payload.get("selection_mode"))
        normalized["confirmation_phrase"] = str(payload.get("confirmation_phrase") or "")
    return normalized


def _selection_mode(value: Any) -> str:
    mode = str(value or "live-first")
    if mode not in {"live-first", "cache-first", "latest-only"}:
        raise ValueError("selection_mode must be live-first, cache-first, or latest-only.")
    return mode


def _enum(value: Any, allowed: set[str], field: str) -> str:
    text = str(value or "").strip().lower()
    if text not in allowed:
        raise ValueError(f"{field} must be one of: {', '.join(sorted(allowed))}.")
    return text


def _earnings_date(value: Any) -> str:
    text = str(value or "tomorrow").strip().lower()
    if text in {"today", "tomorrow"}:
        return text
    try:
        parsed = date.fromisoformat(text)
    except Exception as exc:
        raise ValueError("earnings_date must be today, tomorrow, or YYYY-MM-DD.") from exc
    if parsed < date.today() - timedelta(days=370) or parsed > date.today() + timedelta(days=370):
        raise ValueError("earnings_date must be within one year of today.")
    return parsed.isoformat()


def _bounded_float(value: Any, *, default: float, minimum: float, maximum: float, field: str) -> float:
    try:
        parsed = float(default if value in (None, "") else value)
    except Exception as exc:
        raise ValueError(f"{field} must be numeric.") from exc
    if parsed < minimum or parsed > maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}.")
    return parsed


def _preflight_place_from_preview(normalized: dict[str, Any], *, expected_mode: str, phrase_prefix: str) -> DashboardActionPreflightResult:
    preview_id = str(normalized.get("dashboard_preview_id") or "")
    manifest = read_preview_manifest(preview_id)
    if not manifest:
        return DashboardActionPreflightResult(status="blocked", errors=["Sandbox place requires a matching dashboard preview manifest."], normalized_payload=normalized)
    if manifest.get("execution_mode") != expected_mode:
        return DashboardActionPreflightResult(status="blocked", errors=["Preview manifest execution mode does not match sandbox place."], normalized_payload=normalized)
    if _is_expired(manifest.get("expires_at")):
        return DashboardActionPreflightResult(status="blocked", errors=["Preview manifest expired. Run sandbox preview again."], normalized_payload=normalized)
    target = int(manifest.get("target_order_count") or normalized.get("target_orders") or 0)
    tickets = int(manifest.get("tickets_previewed") or 0)
    expected = f"{phrase_prefix} {tickets} ORDERS"
    partial = f"{phrase_prefix} PARTIAL {tickets} OF {target} ORDERS"
    phrase = str(normalized.get("confirmation_phrase") or "").strip()
    if phrase not in {expected, partial}:
        return DashboardActionPreflightResult(status="blocked", errors=[f"Confirmation phrase must match: {expected}" + (f" or {partial}" if tickets != target else "")], normalized_payload=normalized)
    if tickets < target and not normalized.get("allow_partial_execution_batch", True):
        return DashboardActionPreflightResult(status="blocked", errors=["Partial sandbox batch is blocked because a full batch was required."], normalized_payload=normalized)
    if not bool(manifest.get("place_bridge_available", False)):
        return DashboardActionPreflightResult(status="blocked", errors=["Safe place-from-dashboard-preview bridge is not available yet; refusing to rerun selection from the dashboard."], normalized_payload=normalized)
    return DashboardActionPreflightResult(status="passed", normalized_payload={**normalized, "preview_manifest": manifest})


def _preflight_sell_from_preview(normalized: dict[str, Any]) -> DashboardActionPreflightResult:
    preview_id = str(normalized.get("dashboard_preview_id") or "")
    manifest = read_preview_manifest(preview_id)
    if not manifest:
        return DashboardActionPreflightResult(status="blocked", errors=["Sandbox sell place requires a matching sell preview manifest."], normalized_payload=normalized)
    if manifest.get("execution_mode") != "sandbox_sell_preview":
        return DashboardActionPreflightResult(status="blocked", errors=["Preview manifest execution mode does not match sandbox sell."], normalized_payload=normalized)
    if _is_expired(manifest.get("expires_at")):
        return DashboardActionPreflightResult(status="blocked", errors=["Sell preview manifest expired. Run sell preview again."], normalized_payload=normalized)
    expected = "SELL SANDBOX " + ",".join(manifest.get("ticket_symbols", []))
    if str(normalized.get("confirmation_phrase") or "").strip() != expected:
        return DashboardActionPreflightResult(status="blocked", errors=[f"Confirmation phrase must match: {expected}"], normalized_payload=normalized)
    if not bool(manifest.get("place_bridge_available", False)):
        return DashboardActionPreflightResult(status="blocked", errors=["Safe sell-place-from-dashboard-preview bridge is not available yet."], normalized_payload=normalized)
    return DashboardActionPreflightResult(status="passed", normalized_payload={**normalized, "preview_manifest": manifest})


def _is_expired(expires_at: Any) -> bool:
    if not expires_at:
        return True
    try:
        text = str(expires_at).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt <= datetime.now(timezone.utc)
    except Exception:
        return True
