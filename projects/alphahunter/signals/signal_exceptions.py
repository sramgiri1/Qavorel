"""Signal engine exceptions."""


class SignalError(Exception):
    """Base signal exception."""


class SignalConfigurationError(SignalError):
    """Raised when signal config is invalid."""


class SignalCalculationError(Exception):
    """Raised internally for missing or invalid signal inputs."""

    def __init__(self, code: str, message: str, missing_inputs: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.missing_inputs = missing_inputs or []


class SignalValidationError(SignalError):
    """Raised when a signal does not validate against the Phase 1 schema."""
