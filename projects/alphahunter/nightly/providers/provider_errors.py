"""Provider errors for the nightly scanner fallback layer."""

from __future__ import annotations


class ProviderError(RuntimeError):
    """Base provider error."""


class ProviderUnavailableError(ProviderError):
    """Provider is disabled or missing credentials."""


class ProviderResponseError(ProviderError):
    """Provider returned an invalid, empty, or failed response."""

