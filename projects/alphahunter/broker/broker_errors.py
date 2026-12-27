"""Broker integration exceptions."""

from __future__ import annotations


class BrokerError(RuntimeError):
    """Base broker integration error."""


class BrokerConfigError(BrokerError):
    """Configuration is missing or unsafe."""


class BrokerAuthError(BrokerError):
    """OAuth or token handling failed."""


class BrokerHTTPError(BrokerError):
    """Broker HTTP request failed."""

    def __init__(self, message: str, *, status_code: int | None = None, headers: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.headers = headers or {}


class BrokerSafetyError(BrokerError):
    """A safety gate blocked broker activity."""


class BrokerOrderError(BrokerError):
    """Order preview/place/cancel validation failed."""

