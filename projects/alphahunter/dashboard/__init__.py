"""Qavorel static dashboard scaffold."""

from .dashboard_state_builder import build_mock_dashboard_state
from .dashboard_types import DashboardActionDefinition, DashboardState

__all__ = ["DashboardActionDefinition", "DashboardState", "build_mock_dashboard_state"]
