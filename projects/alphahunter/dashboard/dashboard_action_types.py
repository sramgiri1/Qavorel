"""Typed contracts for safe dashboard actions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SAFE_ANALYSIS_ACTIONS = {
    "analyze_ticker",
    "run_research",
    "run_earnings",
    "analyze_earnings_date",
    "post_event_earnings_recheck",
    "refresh_portfolio",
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
    "run_profile_doctor",
    "run_reliability_check",
    "refresh_dashboard",
}
ETRADE_CONNECTION_ACTIONS = {
    "etrade_fix_connection",
    "etrade_renew_token",
    "etrade_start_manual_oauth_login",
    "etrade_submit_oauth_verifier",
    "etrade_list_accounts",
    "etrade_select_account",
    "etrade_test_quote",
    "etrade_cancel_oauth_flow",
    "etrade_revoke_token",
}
BROKER_PREVIEW_ACTIONS = {
    "sandbox_preview",
    "sandbox_sell_preview",
    "production_preview",
    "live_canary_dry_run",
}
SANDBOX_PLACE_ACTIONS = {
    "sandbox_place_from_preview",
    "sandbox_sell_place_from_preview",
}
LOCKED_ACTIONS = {
    "production_place",
    "live_place",
    "live_multi_order_place",
    "direct_broker_order",
}
ALLOWED_ACTIONS = SAFE_ANALYSIS_ACTIONS | ETRADE_CONNECTION_ACTIONS | BROKER_PREVIEW_ACTIONS | SANDBOX_PLACE_ACTIONS | LOCKED_ACTIONS


@dataclass(frozen=True)
class DashboardActionRequest:
    action_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    token: str = ""
    action_id: str = ""
    requested_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DashboardCommandSpec:
    action_type: str
    profile: str
    args: list[str]
    broker_preview_expected: bool = False
    broker_place_expected: bool = False
    production_endpoint_expected: bool = False
    mutating: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DashboardActionResult:
    action_id: str
    action_type: str
    status: str
    message: str
    profile: str = ""
    args_redacted: list[str] = field(default_factory=list)
    command_args_redacted: list[str] = field(default_factory=list)
    output_paths: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    mutating: bool = False
    broker_preview_called: bool = False
    broker_place_called: bool = False
    production_place_called: bool = False
    production_endpoint_used: bool = False
    live_orders_placed: int = 0
    preview_manifest_id: str | None = None
    preflight_status: str = "not_run"
    current_stage: str = "completed"
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DashboardPreviewManifest:
    dashboard_preview_id: str
    action_id: str
    generated_at: str
    expires_at: str
    execution_mode: str
    target_order_count: int
    tickets_previewed: int
    ticket_hash: str
    ticket_symbols: list[str] = field(default_factory=list)
    quantities: dict[str, int] = field(default_factory=dict)
    limit_prices: dict[str, float] = field(default_factory=dict)
    execution_fill_report_path: str = ""
    sandbox_preview_report_path: str = ""
    production_endpoint_used: bool = False
    live_orders_placed: int = 0
    place_allowed: bool = False
    place_bridge_available: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
