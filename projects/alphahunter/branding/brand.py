"""Central Qavorel brand constants."""

from __future__ import annotations

from typing import Any

PRODUCT_BRAND = "Qavorel"
PRODUCT_LEGACY_NAME = "AlphaHunter"
PRODUCT_DESCRIPTION = "enterprise-grade market intelligence and research execution platform"
MARKET_BRIEF_NAME = "Qavorel Market Brief"
SP500_BRIEF_NAME = "Qavorel S&P 500 Nightly Brief"
RESEARCH_CONSOLE_NAME = "Qavorel Research Console"
RESEARCH_PLANS_NAME = "Qavorel Research Plans"
TRADE_GUARD_NAME = "Qavorel TradeGuard"
EVIDENCE_LAB_NAME = "Qavorel Evidence Lab"
CORE_50_NAME = "Qavorel Core 50"
PREVIEW_DESK_NAME = "Qavorel Preview Desk"
TAGLINE_SHORT = "Market intelligence. Setup discipline. Trade readiness."
TAGLINE_LONG = "Market intelligence with evidence, discipline, and risk control."
BRAND_LOGO_ALT = "Qavorel — Quantified, Validated, Reliable"
SP500_BRIEF_ALT = "Qavorel S&P 500 Nightly Brief — Top Movers, Top Setups, Emerging Leaders, Risk, Research Plans"
ICON_ALT = "Qavorel"


def brand_metadata() -> dict[str, str]:
    return {
        "product_brand": PRODUCT_BRAND,
        "legacy_project_name": PRODUCT_LEGACY_NAME,
        "internal_namespace": "projects.alphahunter",
        "product_description": PRODUCT_DESCRIPTION,
    }


def get_brand_asset_path(asset_role: str, size: int | str | None = None) -> str:
    from .brand_assets import optimized_asset_path, source_asset_path

    path = optimized_asset_path(asset_role, size)
    return str(path if path.exists() else source_asset_path(asset_role))


def get_brand_asset_cid(asset_role: str) -> str:
    from .brand_assets import asset_cid

    return asset_cid(asset_role)


def get_brand_asset_data_uri(asset_role: str, size: int | str | None = None) -> str:
    from .brand_assets import asset_data_uri

    return asset_data_uri(asset_role, size)


def get_email_header_logo(run_mode: str | None) -> str:
    from .brand_assets import email_logo_role

    return email_logo_role(run_mode)


def get_report_header_logo(run_mode: str | None) -> str:
    from .brand_assets import report_logo_role

    return report_logo_role(run_mode)


def brand_text(value: Any) -> Any:
    """Rebrand user-facing text while preserving internal package path strings."""
    if not isinstance(value, str):
        return value
    text = value
    protected = {
        "projects.alphahunter": "__QAVOREL_INTERNAL_NAMESPACE__",
        "projects/alphahunter": "__QAVOREL_INTERNAL_PATH__",
        "legacy_project_name\": \"AlphaHunter": "legacy_project_name\": \"__QAVOREL_LEGACY_NAME__",
        "legacy_project_name': 'AlphaHunter": "legacy_project_name': '__QAVOREL_LEGACY_NAME__",
    }
    for needle, token in protected.items():
        text = text.replace(needle, token)
    replacements = [
        ("AlphaHunter S&P 500 Nightly Brief", SP500_BRIEF_NAME),
        ("AlphaHunter Market Intelligence Brief", MARKET_BRIEF_NAME),
        ("AlphaHunter Interactive Report", RESEARCH_CONSOLE_NAME),
        ("AlphaHunter Research Plans", RESEARCH_PLANS_NAME),
        ("AlphaHunter Trade Audit", f"{TRADE_GUARD_NAME} Audit"),
        ("AlphaHunter Broker Audit", f"{TRADE_GUARD_NAME} Audit"),
        ("AlphaHunter Trading Guardrails", TRADE_GUARD_NAME),
        ("AlphaHunter Provider Validation", "Qavorel Provider Validation"),
        ("AlphaHunter Attachment Manifest", "Qavorel Attachment Manifest"),
        ("AlphaHunter Report Copy Quality", "Qavorel Report Copy Quality"),
        ("AlphaHunter Scanner Issue", "Qavorel Analysis Issue"),
        ("AlphaHunter digest build failed", "Qavorel digest build failed"),
        ("Generated from saved AlphaHunter data", "Generated from saved Qavorel data"),
        ("generated from saved AlphaHunter data", "generated from saved Qavorel data"),
        ("saved AlphaHunter data", "saved Qavorel data"),
        ("AlphaHunter folder", "Qavorel workspace"),
        ("outside the AlphaHunter folder", "outside the Qavorel workspace"),
        ("AlphaHunter outputs", "Qavorel outputs"),
        ("AlphaHunter data", "Qavorel data"),
        ("AlphaHunter", PRODUCT_BRAND),
        ("Top Picks", "Top Setups"),
        ("top picks", "top setups"),
        ("Picks Snapshot", "Setups Snapshot"),
        ("Pick Gate", "Setup Gate"),
        ("pick-gate", "setup-gate"),
        ("pick(s)", "setup(s)"),
        ("complete research picks", "complete research setups"),
        ("complete picks", "complete setups"),
        ("pending candidates are not treated as picks", "pending candidates are not treated as setups"),
        ("Movers are informational and are not automatically picks", "Movers are informational and are not automatically setups"),
        ("Movers are recent price/volume action. Picks require", "Movers are recent price/volume action. Setups require"),
        ("Picks require", "Setups require"),
        ("Pending names are compact only and are not rendered as pick cards", "Pending names are compact only and are not rendered as setup cards"),
        ("No complete S&P 500 picks", "No complete S&P 500 setups"),
        ("research picks", "research setups"),
        ("complete pick", "complete setup"),
        ("complete picks", "complete setups"),
        ("from picks", "from setups"),
        ("as picks", "as setups"),
        ("Mover/Pick", "Mover/Setup"),
        ("Mover / Pick", "Mover / Setup"),
        ("mover/pick", "mover/setup"),
        ("movers and picks", "movers and setups"),
        ("movers and complete picks", "movers and complete setups"),
        ("picks", "setups"),
        ("Picks", "Setups"),
        ("Picks +", "Setups +"),
        ("+ No Complete Picks", "+ No Complete Setups"),
        ("No Complete Picks", "No Complete Setups"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    restore = {
        "__QAVOREL_INTERNAL_NAMESPACE__": "projects.alphahunter",
        "__QAVOREL_INTERNAL_PATH__": "projects/alphahunter",
        "__QAVOREL_LEGACY_NAME__": PRODUCT_LEGACY_NAME,
    }
    for token, value in restore.items():
        text = text.replace(token, value)
    return text
