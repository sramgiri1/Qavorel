"""Exceptions for AlphaHunter scoring."""

from __future__ import annotations


class ScoringError(Exception):
    """Base scoring exception."""


class ScoringConfigurationError(ScoringError):
    """Raised when scoring configuration is invalid."""


class ScoreCalculationError(ScoringError):
    """Raised when a score cannot be calculated."""


class ScoreValidationError(ScoringError):
    """Raised when a score fails schema validation."""

