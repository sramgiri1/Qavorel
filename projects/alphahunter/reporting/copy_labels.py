"""Human-readable labels for AlphaHunter report copy."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo


FLAG_LABELS = {
    "partial_data_fetch_warning": "Partial data warning",
    "partial_data_warning": "Partial data warning",
    "negative_free_cash_flow": "Negative free cash flow",
    "high_debt_to_equity": "High debt-to-equity",
    "no_high_confidence_catalyst_available": "No strong catalyst found",
    "no_completed_outcome_windows": "Outcome tracking still warming up",
    "no_completed_outcome_window": "Outcome tracking still warming up",
    "provider_data_fresh": "Provider data is fresh",
    "dropped_from_top_25": "Dropped from Top 25",
    "brain_risk_penalty_4": "Risk penalty applied",
    "technical_overextension_risk": "Technical overextension risk",
    "stoch_rsi_overextended": "Stoch RSI overextended",
    "ulcer_risk_elevated": "Elevated drawdown risk",
    "volatility_expanding": "Volatility is expanding",
    "macd_deteriorating": "MACD is weakening",
    "macd_negative": "MACD is negative",
    "medium_confidence": "Medium confidence",
    "upcoming_earnings": "Upcoming earnings",
    "missing_fundamentals": "Missing fundamentals",
    "provider_warning": "Provider warning",
    "stale_noncritical_data": "Optional data may be stale",
    "critical_price_missing": "Critical price missing",
    "critical_fundamentals_missing": "Critical fundamentals missing",
    "stale_critical_price": "Critical price may be stale",
    "severe_provider_conflict": "Severe provider conflict",
    "financing_dilution_risk": "Financing or dilution risk",
    "legal_regulatory_risk": "Legal or regulatory risk",
    "liquidity_failure": "Liquidity risk",
    "price_above_sma_50": "Price above 50-day average",
    "price_above_sma_200": "Price above 200-day average",
    "macd_positive": "MACD is positive",
    "macd_improving": "MACD is improving",
    "momentum_healthy": "Momentum is healthy",
    "momentum_overextended": "Momentum is stretched",
    "volume_confirmed": "Volume confirms the move",
    "cmf_positive": "Money flow is positive",
    "obv_rising": "OBV is rising",
    "bollinger_overextended": "Above upper Bollinger band",
    "mfi_overbought": "MFI is overbought",
    "vwap_support": "VWAP support",
    "breakout_watch": "Breakout watch",
    "volume_surge_watch": "Volume surge watch",
    "new_entrants": "New Top 25 entrant",
    "rising_candidates": "Rising score",
}


SIGNAL_LABELS = {
    "STRONG_BUY": "Strong Buy",
    "BUY": "Buy",
    "WATCH": "Watch",
    "HOLD": "Hold",
    "SELL_REVIEW": "Sell Review",
    "SELL": "Sell",
    "AVOID": "Avoid",
    "NEEDS_REVIEW": "Needs Review",
    "DATA_BLOCKED": "Data Blocked",
}


PROVIDER_STATUS_LABELS = {
    "passed": "Healthy",
    "ok": "Healthy",
    "healthy": "Healthy",
    "available": "Healthy",
    "success": "Healthy",
    "passed_with_warnings": "Warning",
    "warning": "Warning",
    "partial": "Warning",
    "degraded": "Degraded",
    "fallback": "Degraded",
    "partial_success": "Degraded",
    "failed": "Failed",
    "missing": "Failed",
    "error": "Failed",
}


def humanize_flag(flag: Any) -> str:
    text = str(flag or "").strip()
    if not text:
        return ""
    key = text.lower().replace(" ", "_").replace("-", "_")
    if key in FLAG_LABELS:
        return FLAG_LABELS[key]
    return " ".join(part for part in key.split("_") if part).capitalize()


def humanize_signal(signal: Any) -> str:
    text = str(signal or "").strip().upper()
    return SIGNAL_LABELS.get(text, text.replace("_", " ").title() if text else "n/a")


def provider_status_to_human(status: Any) -> str:
    text = str(status or "unknown").strip().lower()
    return PROVIDER_STATUS_LABELS.get(text, "Unknown")


def freshness_status_to_human(status: Any) -> str:
    text = str(status or "unknown").strip().lower().replace("_", " ")
    if text in {"fresh", "ok", "healthy"}:
        return "Fresh"
    if text in {"stale", "expired"}:
        return "Stale"
    if text in {"warning", "mixed"}:
        return "Warning"
    if text in {"missing", "unavailable"}:
        return "Unavailable"
    return "Unknown"


def analysis_status_to_human(status: Any, errors: Any = None) -> str:
    if errors:
        return "Action Needed"
    text = str(status or "unknown").strip().lower()
    if text in {"ok", "passed", "success", "ready", "completed", "digest_preview", "report_copy_check"}:
        return "Analysis Ready"
    if text in {"warning", "partial", "passed_with_warnings"}:
        return "Review Needed"
    if text in {"failed", "error"}:
        return "Action Needed"
    return "Status Unknown"


def data_mode_to_human(mode: Any) -> str:
    text = str(mode or "").strip().lower().replace("_", " ")
    if text in {"local outputs only", "local output mode", "cache only", "local only", "saved data mode"}:
        return "Saved Data Mode"
    if text in {"live used", "live", "provider live"}:
        return "Live Provider Data"
    if text in {"cache used", "cache"}:
        return "Local Cache"
    return "Saved Data Mode" if not text else text[:1].upper() + text[1:]


def format_generated_timestamp(value: Any, timezone_name: str = "America/New_York") -> str:
    text = str(value or "").strip()
    if not text:
        return "Generated time unavailable"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    try:
        local = parsed.astimezone(ZoneInfo(timezone_name))
        zone_label = "ET" if timezone_name == "America/New_York" else local.tzname() or timezone_name
    except Exception:
        local = parsed.astimezone(timezone.utc)
        zone_label = "UTC"
    hour = local.strftime("%I").lstrip("0") or "0"
    return f"{local.strftime('%B')} {local.day}, {local.year}, {hour}:{local.strftime('%M %p')} {zone_label}"


def sentence_case(text: Any) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    return value[:1].upper() + value[1:]
