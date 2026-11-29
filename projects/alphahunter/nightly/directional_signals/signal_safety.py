"""Safety checks for M15 directional signal outputs."""

from __future__ import annotations

import re
from typing import Any

from ..production_hygiene import fixture_tickers_allowed, is_fixture_ticker


SIGNAL_DISCLAIMER = "These directional signals are generated for research workflow support. They do not execute trades, place orders, connect to brokers, or guarantee performance. Manual review is required before any investment decision."

BANNED_PATTERNS = [
    r"execute\s+buy",
    r"execute\s+sell",
    r"place\s+order",
    r"submit\s+order",
    r"send\s+order",
    r"broker\s+api",
    r"connect\s+to\s+broker",
    r"enter\s+position\s+automatically",
    r"exit\s+position\s+automatically",
    r"guaranteed\s+return",
    r"risk-free",
    r"will\s+outperform",
    r"will\s+skyrocket",
]

BROKER_ORDER_KEYS = {"order_id", "order_ticket", "broker", "broker_account", "execution_price", "quantity", "shares_to_buy", "shares_to_sell"}


def run_signal_safety_checks(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    text = str(payload).replace(SIGNAL_DISCLAIMER, "")
    if "enabled" not in payload.get("summary", {}):
        errors.append("enabled status missing from summary")
    for record in payload.get("signals", []):
        if is_fixture_ticker(record.get("ticker")) and not fixture_tickers_allowed(payload):
            warnings.append(f"{record.get('ticker')}: fixture ticker present in production directional signal output")
        if not record.get("manual_confirmation_required"):
            errors.append(f"{record.get('ticker')}: manual confirmation flag missing")
        if not record.get("no_trade_execution"):
            errors.append(f"{record.get('ticker')}: no-trade-execution flag missing")
        if not record.get("no_broker_integration"):
            errors.append(f"{record.get('ticker')}: no-broker-integration flag missing")
        extra_keys = BROKER_ORDER_KEYS & set(record)
        if extra_keys:
            errors.append(f"{record.get('ticker')}: broker/order fields present: {sorted(extra_keys)}")
    for pattern in BANNED_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            errors.append(f"blocked execution or certainty language detected: {pattern}")
    return {"passed": not errors, "status": "passed" if not errors else "failed", "warnings": warnings, "errors": errors}
