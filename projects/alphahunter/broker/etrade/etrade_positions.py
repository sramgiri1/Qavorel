"""E*TRADE portfolio endpoints."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_account_selection import MISSING_ACCOUNT_ID_KEY_MESSAGE


def get_positions(client: Any, account_id_key: str) -> Any:
    if not account_id_key:
        raise BrokerSafetyError(MISSING_ACCOUNT_ID_KEY_MESSAGE)
    return client.request("GET", f"/v1/accounts/{account_id_key}/portfolio").data
