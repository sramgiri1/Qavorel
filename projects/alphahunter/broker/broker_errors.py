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


class BrokerSafetyError(BrokerError):
    """A safety gate blocked broker activity."""


class BrokerOrderError(BrokerError):
    """Order preview/place/cancel validation failed."""

