"""Exceptions for AlphaHunter evidence package generation."""

from __future__ import annotations


class EvidenceError(Exception):
    """Base evidence error."""


class EvidenceConfigurationError(EvidenceError):
    """Raised when evidence configuration is invalid."""


class EvidenceClaimError(EvidenceError):
    """Raised when a claim cannot be built safely."""


class EvidenceValidationError(EvidenceError):
    """Raised when evidence validation fails."""

