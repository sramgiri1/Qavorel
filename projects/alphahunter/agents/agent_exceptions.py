"""Custom exceptions for AlphaHunter research agents."""

from __future__ import annotations


class AgentError(Exception):
    """Base exception for agent failures."""


class AgentConfigurationError(AgentError):
    """Raised when agent configuration is invalid."""


class ResearchContextError(AgentError):
    """Raised when required research context is unavailable."""


class AgentSafetyError(AgentError):
    """Raised when an output fails safety checks."""
