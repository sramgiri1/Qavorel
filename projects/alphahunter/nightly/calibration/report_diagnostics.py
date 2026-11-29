"""Report completeness and safety diagnostics."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..report import DISCLAIMER
from .calibration_types import ReportDiagnostic

CALIBRATION_DISCLAIMER = "This calibration report is for research workflow improvement only. It is not investment advice and does not recommend buying, selling, or holding any security."

BANNED_TERMS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"strong\s+buy",
    r"strong\s+sell",
    r"invest\s+now",
    r"\bguaranteed\b",
    r"sure\s+thing",
    r"\bskyrocket\b",
    r"\bmoonshot\b",
    r"risk-free",
    r"financial\s+advice",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"will\s+outperform",
]


def build_report_diagnostics(config: dict[str, Any]) -> list[ReportDiagnostic]:
    inputs = config.get("input_files", {})
    report_md = resolve_path(inputs.get("latest_report_json", "projects/alphahunter/output/nightly/latest_report.json")).with_suffix(".md")
    latest_json = resolve_path(inputs.get("latest_report_json", "projects/alphahunter/output/nightly/latest_report.json"))
    top_json = resolve_path(inputs.get("top_25_json", "projects/alphahunter/output/nightly/top_25.json"))
    brain_json = resolve_path(inputs.get("brain_v2_top_25_json", "projects/alphahunter/output/nightly/brain_v2_top_25.json"))
    diagnostics = [
        _exists("latest_report.md exists", report_md),
        _exists("latest_report.json exists", latest_json),
        _exists("top_25.json exists", top_json),
        _exists("brain_v2_top_25.json exists", brain_json),
    ]
    markdown = report_md.read_text(encoding="utf-8") if report_md.exists() else ""
    latest_payload = _read_json(latest_json)
    top_payload = _read_json(top_json)
    diagnostics.extend([
        _contains("Top 25 section exists", markdown, "Top 25"),
        _contains("new entrants section exists", markdown, "New Entrants"),
        _contains("score gainers section exists", markdown, "Biggest Score Gainers"),
        _contains("breakout section exists", markdown, "Breakout Candidates"),
        _contains("volume surge section exists", markdown, "Volume Surge Candidates"),
        _contains("high-risk section exists", markdown, "High-Risk / Low-Confidence Watch"),
        _contains("provider summary exists", markdown, "Provider / Data Quality"),
        _contains("disclaimer exists", markdown, DISCLAIMER),
        _json_check("Brain v2 fields exist", any("brain_v2" in item for item in top_payload if isinstance(item, dict))),
        _json_check("reasons exist", all(item.get("reasons") for item in top_payload if isinstance(item, dict))),
        _json_check("risk flags exist", all("risk_flags" in item for item in top_payload if isinstance(item, dict))),
        _json_check("missing data notes exist", all("missing_data" in item for item in top_payload if isinstance(item, dict))),
        _json_check("provider summary exists in JSON", bool(latest_payload.get("provider_summary"))),
        _json_check("no recommendation language appears", not contains_banned_language(markdown)),
    ])
    return diagnostics


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(DISCLAIMER, "").replace(CALIBRATION_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_TERMS)


def _exists(name: str, path: Path) -> ReportDiagnostic:
    return ReportDiagnostic(name, path.exists(), "high" if not path.exists() else "info", f"{path}")


def _contains(name: str, text: str, needle: str) -> ReportDiagnostic:
    passed = needle in text
    return ReportDiagnostic(name, passed, "medium" if not passed else "info", "present" if passed else "missing")


def _json_check(name: str, passed: bool) -> ReportDiagnostic:
    return ReportDiagnostic(name, passed, "medium" if not passed else "info", "passed" if passed else "failed")


def _read_json(path: Path) -> Any:
    if not path.exists():
        return [] if path.name.startswith("top") or path.name.startswith("brain") else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return [] if path.name.startswith("top") or path.name.startswith("brain") else {}
