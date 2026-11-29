"""Provider-layer exceptions.

Provider adapters may raise these internally, but public provider methods should
return structured ProviderResult objects rather than exposing raw stack traces.
"""


class ProviderError(Exception):
    """Base provider exception."""


class ProviderNotImplementedError(ProviderError):
    """Raised when a provider capability has not been implemented yet."""


class ProviderConfigurationError(ProviderError):
    """Raised when provider configuration is missing or invalid."""


class ProviderAuthenticationError(ProviderError):
    """Raised when provider authentication fails."""


class ProviderRateLimitError(ProviderError):
    """Raised when a provider rate limit is reached."""


class ProviderValidationError(ProviderError):
    """Raised when normalized data fails schema validation."""


class ProviderNoDataError(ProviderError):
    """Raised when a provider has no data for a request."""


class ProviderNormalizationError(ProviderError):
    """Raised when provider payload normalization fails."""
