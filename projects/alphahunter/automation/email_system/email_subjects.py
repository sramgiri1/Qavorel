"""Global Qavorel email subject rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND


def build_subject(email_kind: str, *, date: str | None = None, count: int | None = None, test_mode: bool = False, profile_name: str = "", failure_stage: str = "", target_label: str = "") -> str:
    date = date or datetime.now(timezone.utc).date().isoformat()
    if email_kind == "earnings_calendar":
        base = f"{PRODUCT_BRAND} Earnings Calendar Brief"
        if target_label:
            base += f" - {target_label}"
        base += f" - {date}"
    elif email_kind == "sandbox_order_buy":
        base = f"{PRODUCT_BRAND} Sandbox Paper Orders - {int(count or 0)} Placed - {date}"
    elif email_kind == "sandbox_order_sell":
        base = f"{PRODUCT_BRAND} Sandbox Paper Sell Orders - {int(count or 0)} Placed - {date}"
    elif email_kind == "production_preview":
        base = f"{PRODUCT_BRAND} Production Preview - {int(count or 0)} Previewed - {date}" if count else f"{PRODUCT_BRAND} Production Preview - Failed - {date}"
    elif email_kind == "failure_alert":
        base = f"{PRODUCT_BRAND} Alert - {profile_name or 'PROFILE'} - {failure_stage or 'FAILURE'} - {date}"
    elif email_kind == "sandbox_portfolio":
        base = f"{PRODUCT_BRAND} Sandbox Portfolio - {date}"
    elif email_kind == "reliability_report":
        base = f"{PRODUCT_BRAND} Reliability Report - {date}"
    elif email_kind == "profile_doctor":
        base = f"{PRODUCT_BRAND} Profile Doctor - {date}"
    elif email_kind == "pre_live_evidence":
        base = f"{PRODUCT_BRAND} Pre-Live Evidence - {date}"
    else:
        base = f"{PRODUCT_BRAND} Research Brief - {date}"
    return ensure_test_prefix(base, test_mode=test_mode)


def ensure_test_prefix(subject: str, *, test_mode: bool) -> str:
    if test_mode and not subject.startswith("TEST - "):
        return f"TEST - {subject}"
    return subject


def subject_date(value: Any) -> str:
    text = str(value or "")
    if len(text) >= 10:
        return text[:10]
    return datetime.now(timezone.utc).date().isoformat()
