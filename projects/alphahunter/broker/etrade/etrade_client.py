"""Native E*TRADE client facade."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerSafetyError

from .etrade_accounts import get_open_orders, list_accounts
from .etrade_balances import get_balance
from .etrade_config import load_etrade_config
from .etrade_http import ETradeHttpClient
from .etrade_market_data import get_quotes
from .etrade_positions import get_positions
from .etrade_token_store import load_token
from .etrade_types import OAuthToken


class ETradeClient:
    def __init__(self, config: dict[str, Any] | None = None, token: OAuthToken | None = None, opener: Any | None = None):
        self.config = config or load_etrade_config()
        self.token = token or load_token(config=self.config)
        self.http = ETradeHttpClient(self.config, token=self.token, opener=opener)

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        return self.http.request(method, path, **kwargs)

    def ensure_read_only_allowed(self) -> None:
        if not self.config.get("enabled") or not self.config.get("allow_read_only"):
            raise BrokerSafetyError("E*TRADE read-only mode is disabled.")

    def accounts(self) -> Any:
        self.ensure_read_only_allowed()
        return list_accounts(self.http)

    def balance(self, account_id_key: str) -> Any:
        self.ensure_read_only_allowed()
        return get_balance(self.http, account_id_key)

    def positions(self, account_id_key: str) -> Any:
        self.ensure_read_only_allowed()
        return get_positions(self.http, account_id_key)

    def open_orders(self, account_id_key: str) -> Any:
        self.ensure_read_only_allowed()
        return get_open_orders(self.http, account_id_key)

    def quotes(self, symbols: list[str], *, detail_flag: str = "ALL", require_earnings_date: bool = False) -> Any:
        self.ensure_read_only_allowed()
        return get_quotes(self.http, symbols, detail_flag=detail_flag, require_earnings_date=require_earnings_date)
