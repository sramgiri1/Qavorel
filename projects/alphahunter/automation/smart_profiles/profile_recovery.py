"""Safe recovery helpers for smart-profile preflight."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.etrade.etrade_auth_flow import run_auth_flow


def attempt_etrade_token_renew(config: dict[str, Any]) -> dict[str, Any]:
    """Attempt same-day E*TRADE token renew without logging secrets."""

    try:
        result = run_auth_flow(config, renew=True)
    except Exception as exc:
        return {"attempted": True, "status": "failed", "message": f"{type(exc).__name__}: {exc}"}
    return {"attempted": True, "status": result.get("status"), "message": result.get("message"), "http_status": result.get("http_status")}
