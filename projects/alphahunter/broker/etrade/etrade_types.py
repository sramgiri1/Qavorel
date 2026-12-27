"""Native E*TRADE adapter types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class OAuthToken:
    token: str
    token_secret: str
    issued_at: str
    environment: str = "sandbox"
    account_id_key: str | None = None
    token_type: str = "access_token"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ETradeResponse:
    status_code: int
    data: Any = None
    text: str = ""
    headers: dict[str, Any] = field(default_factory=dict)
    url: str = ""


@dataclass
class ETradeOrderTicket:
    symbol: str
    quantity: int
    limit_price: float
    order_action: str = "BUY"
    price_type: str = "LIMIT"
    security_type: str = "EQ"
    market_session: str = "REGULAR"
    order_term: str = "GOOD_FOR_DAY"
    routing_destination: str = "AUTO"
    client_order_id: str | None = None
    stop_price: float | None = None
    run_id: str | None = None
    attempt: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ETradePreviewResult:
    preview_id: str | None
    status: str
    messages: list[str] = field(default_factory=list)
    estimated_total: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
