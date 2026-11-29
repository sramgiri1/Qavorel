"""Markdown rendering for AlphaHunter evidence outputs."""

from __future__ import annotations

from typing import Any


DISCLAIMER = "Evidence packages are research support artifacts, not investment advice."


def _line_items(items: list[dict[str, Any]], limit: int = 8) -> list[str]:
    if not items:
        return ["- None recorded."]
    return [f"- {item.get('claim', 'Missing claim')}" for item in items[:limit]]


def render_package_markdown(package: dict[str, Any], score_record: dict[str, Any] | None = None) -> str:
    score_text = "unavailable"
    if score_record:
        score_text = f"{score_record.get('total_score')} / {score_record.get('max_score', 100)}"
    component_lines = []
    if score_record:
        for component in score_record.get("component_scores", []):
            component_lines.append(
                f"- {component.get('component_name')}: {component.get('score')} / {component.get('max_score')}"
            )
    if not component_lines:
        component_lines.append("- None recorded.")

    source_ids = [source.get("source_id") for source in package.get("source_references", [])[:12]]
    source_lines = [f"- {source_id}" for source_id in source_ids if source_id] or ["- None recorded."]
    missing_lines = [
        f"- {item.get('field')}: {item.get('reason')} ({item.get('impact')})"
        for item in package.get("missing_data", [])[:12]
    ] or ["- None recorded."]

    lines = [
        f"# Evidence Package: {package['ticker']}",
        "",
        f"- Linked Alpha Score: {score_text}",
        f"- Evidence package ID: {package['id']}",
        f"- Audit status: {package['audit_status']}",
        f"- Confidence: {package['confidence']}",
        "",
        "## Component Score Summary",
        *component_lines,
        "",
        "## Top Positive Evidence",
        *_line_items(package.get("positive_evidence", []), 10),
        "",
        "## Top Negative Evidence",
        *_line_items(package.get("negative_evidence", []), 10),
        "",
        "## Missing Data",
        *missing_lines,
        "",
        "## Source Reference Summary",
        *source_lines,
        "",
        f"Disclaimer: {DISCLAIMER}",
        "",
    ]
    return "\n".join(lines)


def render_summary_markdown(index: dict[str, Any], summary: dict[str, Any]) -> str:
    package_lines = []
    for package in index.get("packages", []):
        package_lines.append(
            "| {ticker} | {score_id} | {audit_status} | {confidence} | {json_path} | {markdown_path} |".format(
                **package
            )
        )
    if not package_lines:
        package_lines.append("| None | None | None | None | None | None |")

    lines = [
        "# AlphaHunter Evidence Package Summary",
        "",
        f"- Build timestamp: {summary['generated_at']}",
        f"- Evidence version: {summary['evidence_version']}",
        f"- Total packages created: {summary['packages_created']}",
        f"- Failed packages: {summary['packages_failed']}",
        "",
        "## Evidence Type Summary",
        *[f"- {key}: {value}" for key, value in summary.get("evidence_count_by_type", {}).items()],
        "",
        "## Missing Data Summary",
        *[f"- {key}: {value}" for key, value in summary.get("missing_data_summary", {}).items()],
        "",
        "## Validation Summary",
        *[f"- {key}: {value}" for key, value in summary.get("validation_error_summary", {}).items()],
        "",
        "## Package Paths",
        "| Ticker | Score ID | Audit Status | Confidence | JSON | Markdown |",
        "| --- | --- | --- | --- | --- | --- |",
        *package_lines,
        "",
        f"Disclaimer: {DISCLAIMER}",
        "",
    ]
    return "\n".join(lines)
