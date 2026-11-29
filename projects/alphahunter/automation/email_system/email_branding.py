"""Logo and brand helpers for global Qavorel email rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_assets import asset_alt, asset_cid, cid_img_tag, inline_image_records, optimized_asset_path, source_asset_path


KIND_TO_ROLE = {
    "sp500_research": "sp500_banner",
    "earnings_calendar": "horizontal_logo",
    "sandbox_order_buy": "horizontal_logo",
    "sandbox_order_sell": "horizontal_logo",
    "sandbox_portfolio": "horizontal_logo",
    "production_preview": "horizontal_logo",
    "failure_alert": "horizontal_logo",
    "profile_doctor": "horizontal_logo",
    "reliability_report": "horizontal_logo",
    "pre_live_evidence": "horizontal_logo",
    "ticker_analysis": "horizontal_logo",
}


def brand_asset_role(email_kind: str) -> str:
    return KIND_TO_ROLE.get(str(email_kind or ""), "horizontal_logo")


def email_inline_images(email_kind: str) -> list[dict[str, Any]]:
    role = brand_asset_role(email_kind)
    run_mode = "sp500-nightly" if role == "sp500_banner" else "standard"
    return inline_image_records(run_mode)


def logo_tag(role: str, *, width: int | None = None) -> str:
    if role == "sp500_banner":
        return cid_img_tag("sp500_banner", width=width or 680, style="display:block;width:100%;max-width:680px;height:auto;margin:0 auto 14px;border:0;border-radius:10px;background:#ffffff;")
    return cid_img_tag("horizontal_logo", width=width or 420, style="display:block;width:100%;max-width:420px;height:auto;margin:0 auto 16px;border:0;background:#ffffff;")


def logo_available(role: str) -> bool:
    path = optimized_asset_path(role, channel="email")
    if path.exists():
        return True
    return source_asset_path(role).exists()


def expected_cid(role: str) -> str:
    return asset_cid(role)


def expected_alt(role: str) -> str:
    return asset_alt(role)
