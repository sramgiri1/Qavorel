"""Paths and constants for the Qavorel dashboard scaffold."""

from __future__ import annotations

from pathlib import Path


DASHBOARD_SOURCE_DIR = Path("projects/alphahunter/dashboard")
UI_DIR = DASHBOARD_SOURCE_DIR / "ui"
TEMPLATE_PATH = UI_DIR / "templates" / "qavorel_dashboard.html"
STATIC_DIR = UI_DIR / "static"
CSS_PATH = STATIC_DIR / "qavorel_dashboard.css"
JS_PATH = STATIC_DIR / "qavorel_dashboard.js"
MOCK_DATA_PATH = UI_DIR / "mock_data" / "qavorel_dashboard_mockup_data.json"
DOCS_DIR = UI_DIR / "docs"

OUTPUT_DIR = Path("projects/alphahunter/output/dashboard/mockups")
OUTPUT_HTML = OUTPUT_DIR / "qavorel_dashboard_mockup.html"
OUTPUT_CSS = OUTPUT_DIR / "qavorel_dashboard_mockup.css"
OUTPUT_JS = OUTPUT_DIR / "qavorel_dashboard_mockup.js"
OUTPUT_DATA = OUTPUT_DIR / "qavorel_dashboard_mockup_data.json"
QUALITY_JSON = OUTPUT_DIR / "qavorel_dashboard_mockup_quality.json"
QUALITY_HTML = OUTPUT_DIR / "qavorel_dashboard_mockup_quality.html"
SCREENSHOT_DIR = OUTPUT_DIR / "screens"

ARTIFACT_ROOT = Path("projects/alphahunter/output")
DASHBOARD_OUTPUT_DIR = ARTIFACT_ROOT / "dashboard"
LATEST_DASHBOARD_HTML = DASHBOARD_OUTPUT_DIR / "latest_dashboard.html"
LATEST_DASHBOARD_CSS = DASHBOARD_OUTPUT_DIR / "latest_dashboard.css"
LATEST_DASHBOARD_JS = DASHBOARD_OUTPUT_DIR / "latest_dashboard.js"
LATEST_DASHBOARD_DATA = DASHBOARD_OUTPUT_DIR / "latest_dashboard.json"
LATEST_DASHBOARD_QUALITY_JSON = DASHBOARD_OUTPUT_DIR / "latest_dashboard_quality.json"
LATEST_DASHBOARD_QUALITY_HTML = DASHBOARD_OUTPUT_DIR / "latest_dashboard_quality.html"
LATEST_SCREENSHOT_DIR = DASHBOARD_OUTPUT_DIR / "screens"
SCREENSHOT_MANIFEST_JSON = DASHBOARD_OUTPUT_DIR / "latest_dashboard_screenshot_manifest.json"
SCREENSHOT_MANIFEST_HTML = DASHBOARD_OUTPUT_DIR / "latest_dashboard_screenshot_manifest.html"
DASHBOARD_ACTION_DIR = DASHBOARD_OUTPUT_DIR / "actions"
DASHBOARD_ACTION_STATUS_JSON = DASHBOARD_ACTION_DIR / "latest_dashboard_action_status.json"
DASHBOARD_ACTION_AUDIT_JSON = DASHBOARD_ACTION_DIR / "latest_dashboard_action_audit.json"
DASHBOARD_ACTION_AUDIT_HTML = DASHBOARD_ACTION_DIR / "latest_dashboard_action_audit.html"
DASHBOARD_ACTION_MANIFEST_JSON = DASHBOARD_ACTION_DIR / "latest_dashboard_action_manifest.json"
DASHBOARD_ACTION_MANIFEST_HTML = DASHBOARD_ACTION_DIR / "latest_dashboard_action_manifest.html"
DASHBOARD_ACTION_SESSION_JSON = DASHBOARD_ACTION_DIR / "latest_dashboard_action_session.json"
DASHBOARD_DEPENDENCY_DOCTOR_JSON = DASHBOARD_OUTPUT_DIR / "latest_dashboard_dependency_doctor.json"
DASHBOARD_DEPENDENCY_DOCTOR_HTML = DASHBOARD_OUTPUT_DIR / "latest_dashboard_dependency_doctor.html"

SCREEN_IDS = [
    "home",
    "analyze",
    "research",
    "execution",
    "sandbox",
    "live",
    "portfolio",
    "earnings",
    "sentiment",
    "providers",
    "reports",
    "actionlog",
]

SCREEN_LABELS = [
    "Home",
    "Analyze",
    "Research",
    "Execution Fill",
    "Sandbox Trading",
    "Live Trading",
    "Portfolio",
    "Earnings",
    "Sentiment",
    "Provider Health",
    "Reports",
    "Action Log",
]
