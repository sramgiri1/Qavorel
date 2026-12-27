"""Defaults for execution fill workflows."""

from __future__ import annotations

from typing import Any

from .execution_fill_types import ExecutionFillRequest, ExecutionMode


def default_execution_fill_config() -> dict[str, Any]:
    return {
        "allow_partial_execution_batch": False,
        "allow_partial_preview_batch": False,
        "place_only_when_requested_count_filled": True,
        "preview_only_when_requested_count_filled": False,
    }


def request_for_sandbox(
    *,
    run_id: str,
    profile_name: str,
    target_ticket_count: int,
    quantity: int | None = None,
    preview_only: bool,
    confirm_place: bool,
    selection_mode: str = "live-first",
    exclude_existing_holdings: bool = True,
    allow_partial_execution_batch: bool = False,
) -> ExecutionFillRequest:
    mode = ExecutionMode.SANDBOX_PREVIEW if preview_only else ExecutionMode.SANDBOX_PLACE
    return ExecutionFillRequest(
        run_id=run_id,
        profile_name=profile_name,
        execution_mode=mode,
        target_ticket_count=target_ticket_count,
        quantity=int(quantity or 1),
        broker_environment="sandbox",
        preview_only=preview_only,
        place_allowed=bool(confirm_place and not preview_only),
        production_place_allowed=False,
        live_place_allowed=False,
        selection_mode=selection_mode,
        exclude_existing_holdings=exclude_existing_holdings,
        allow_partial_execution_batch=allow_partial_execution_batch,
        require_fresh_quote=True,
        require_fresh_news=True,
        require_valid_plan=True,
        require_entry_ready=True,
        require_reward_risk=True,
        sentiment_risk_mode="conservative",
        sentiment_check_required=True,
    )


def request_for_production_preview(
    *,
    run_id: str,
    profile_name: str,
    target_ticket_count: int = 1,
    quantity: int = 1,
    selection_mode: str = "live-first",
    allow_partial_execution_batch: bool = False,
    preflight_errors: list[str] | None = None,
) -> ExecutionFillRequest:
    return ExecutionFillRequest(
        run_id=run_id,
        profile_name=profile_name,
        execution_mode=ExecutionMode.PRODUCTION_PREVIEW,
        target_ticket_count=target_ticket_count,
        quantity=quantity,
        broker_environment="production_preview_only",
        preview_only=True,
        place_allowed=False,
        production_place_allowed=False,
        live_place_allowed=False,
        selection_mode=selection_mode,
        exclude_existing_holdings=True,
        allow_partial_execution_batch=allow_partial_execution_batch,
        require_fresh_quote=True,
        require_fresh_news=True,
        require_valid_plan=True,
        require_entry_ready=True,
        require_reward_risk=True,
        require_broker_preflight=True,
        preflight_errors=list(preflight_errors or []),
        sentiment_risk_mode="conservative",
        sentiment_check_required=True,
    )
